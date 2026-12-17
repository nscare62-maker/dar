"""Realistic Electricity Simulation Engine for GRIDGUARD AI (works without hardware)."""

import math
import random
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Alert,
    AnomalyResult,
    Consumer,
    EnergyReading,
    Inspection,
    Meter,
    SimulationSetting,
)
from app.services.pipeline import process_and_store_reading


def _base_kw_for_connection(connection_type: str, hour: int) -> float:
    """Realistic hourly kW curve by tariff/connection profile."""
    if connection_type == "Residential":
        # Morning (7-9) and evening (18-22) peaks
        curve = 0.45 + 0.55 * math.exp(-((hour - 8) ** 2) / 6.0) + 1.15 * math.exp(-((hour - 20) ** 2) / 7.5)
        if 0 <= hour <= 4:
            curve *= 0.45
        return curve
    if connection_type == "Commercial":
        # Business hours 9-19
        return 0.6 + 2.8 * math.exp(-((hour - 14) ** 2) / 22.0)
    if connection_type == "Industrial":
        # Higher multi-shift load
        return 4.5 + 3.2 * math.exp(-((hour - 13) ** 2) / 36.0)
    if connection_type == "Agricultural":
        # Early morning pump cycle
        return 0.35 + 2.4 * math.exp(-((hour - 6) ** 2) / 8.0)
    return 1.2 + 0.8 * math.sin((hour / 24.0) * math.pi)


async def get_or_create_sim_settings(db: AsyncSession) -> SimulationSetting:
    res = await db.execute(select(SimulationSetting).where(SimulationSetting.config_key == "default"))
    setting = res.scalar_one_or_none()
    if setting is None:
        setting = SimulationSetting(
            config_key="default",
            operating_mode="simulation",
            auto_generate=True,
            interval_seconds=5,
            anomaly_probability=0.12,
            disconnect_probability=0.04,
            feeder_loss_ratio=0.035,
            active_scenario="normal_mixed",
        )
        db.add(setting)
        await db.commit()
        await db.refresh(setting)
    return setting


async def ensure_simulation_topology(db: AsyncSession) -> List[Meter]:
    """Create simulated consumers and upstream/downstream meters if none exist yet."""
    existing = (
        await db.execute(select(Meter).where(Meter.record_source == "simulation"))
    ).scalars().all()
    if existing:
        return list(existing)

    consumer_specs = [
        ("SIM-CON-101", "Aarav Mehta", "aarav.mehta@gridguard-sim.example.com", "Sector 14, Maple Residency Block A", "+91-98100-11201", "Residential", "LT-1 Domestic"),
        ("SIM-CON-102", "GreenLeaf Cold Storage", "ops@greenleaf.example.com", "Industrial Estate Phase II, Plot 18", "+91-98100-11202", "Industrial", "HT-1 Industrial"),
        ("SIM-CON-103", "Metro Mart Retail", "facilities@metromart.example.com", "42 Civic Center Boulevard", "+91-98100-11203", "Commercial", "LT-2 Commercial"),
        ("SIM-CON-104", "Priya Nair", "priya.nair@gridguard-sim.example.com", "19 Lakeview Villas, East Zone", "+91-98100-11204", "Residential", "LT-1 Domestic"),
        ("SIM-CON-105", "SunRise Agro Co-op", "irrigation@sunriseagro.example.com", "Canal Road Farm Cluster 4", "+91-98100-11205", "Agricultural", "LT-3 Agriculture"),
        ("SIM-CON-106", "Precision Foundry Works", "plant@precisionfoundry.example.com", "Plot 7, Heavy Engineering Park", "+91-98100-11206", "Industrial", "HT-1 Industrial"),
        ("SIM-CON-107", "Civic Diagnostic Clinic", "admin@civicclinic.example.com", "88 Station Avenue", "+91-98100-11207", "Commercial", "LT-2 Commercial"),
        ("SIM-CON-108", "Rohan Kulkarni", "rohan.k@gridguard-sim.example.com", "304 Cedar Heights Apartments", "+91-98100-11208", "Residential", "LT-1 Domestic"),
    ]

    consumers: List[Consumer] = []
    for code, name, email, addr, phone, ctype, tariff in consumer_specs:
        c = Consumer(
            consumer_code=code,
            full_name=name,
            email=email,
            address=addr,
            contact_number=phone,
            connection_type=ctype,
            tariff_category=tariff,
            account_status="Active",
            record_source="simulation",
        )
        db.add(c)
        consumers.append(c)
    await db.flush()

    # Two upstream feeder meters (strictly NO invented coordinates: latitude=None, longitude=None)
    feeder_north = Meter(
        meter_code="SIM-FDR-NORTH",
        meter_type="feeder",
        status="Online",
        firmware_version="FDR-3P-v3.0",
        location_label="North Substation 11kV Feeder",
        latitude=None,
        longitude=None,
        record_source="simulation",
    )
    feeder_south = Meter(
        meter_code="SIM-FDR-SOUTH",
        meter_type="feeder",
        status="Online",
        firmware_version="FDR-3P-v3.0",
        location_label="South Industrial Feeder",
        latitude=None,
        longitude=None,
        record_source="simulation",
    )
    db.add_all([feeder_north, feeder_south])
    await db.flush()

    meters: List[Meter] = [feeder_north, feeder_south]
    for idx, consumer in enumerate(consumers, start=1):
        feeder = feeder_north if idx <= 4 else feeder_south
        m = Meter(
            meter_code=f"SIM-MTR-{idx:03d}",
            consumer_id=consumer.id,
            feeder_id=feeder.id,
            meter_type="consumer",
            status="Online",
            firmware_version="PZEM-SIM-2.1",
            location_label=consumer.address,
            latitude=None,
            longitude=None,
            record_source="simulation",
        )
        db.add(m)
        meters.append(m)

    await db.flush()
    return meters


async def seed_simulation_history(db: AsyncSession, hours_back: int = 48) -> None:
    """Populate realistic 48h simulated time-series history and initial investigation cases."""
    existing_count_res = await db.execute(
        select(EnergyReading.id).where(EnergyReading.data_source == "simulation").limit(1)
    )
    if existing_count_res.first() is not None:
        return

    meters = await ensure_simulation_topology(db)
    consumer_map = {
        c.id: c
        for c in (await db.execute(select(Consumer).where(Consumer.record_source == "simulation"))).scalars().all()
    }
    feeders = [m for m in meters if m.meter_type == "feeder"]
    consumer_meters = [m for m in meters if m.meter_type == "consumer"]

    rng = random.Random(42)
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    cum_kwh: Dict[Any, float] = {m.id: 120.0 + idx * 35.0 for idx, m in enumerate(meters)}

    for h in range(hours_back, 0, -1):
        ts = now - timedelta(hours=h)
        feeder_totals: Dict[Any, float] = {f.id: 0.0 for f in feeders}

        # Step 1: simulate consumer readings
        step_consumer_rows = []
        for idx, meter in enumerate(consumer_meters):
            consumer = consumer_map.get(meter.consumer_id)
            ctype = consumer.connection_type if consumer else "Residential"
            base_kw = _base_kw_for_connection(ctype, ts.hour)
            noise = rng.uniform(0.86, 1.15)
            interval_kwh = round(max(0.05, base_kw * noise), 4)

            # Inject deterministic realistic anomalies in history for ML & investigation workflow
            if h == 6 and idx == 1:  # Industrial meter sudden spike
                interval_kwh = round(base_kw * 2.85, 4)
            elif h == 3 and idx == 2:  # Commercial unexplained bypass drop while voltage nominal
                interval_kwh = 0.04
            elif h == 10 and idx == 0 and 0 <= ts.hour <= 4:  # Night spike
                interval_kwh = round(base_kw * 3.4, 4)

            voltage = round(rng.uniform(225.0, 236.0), 2)
            pf = round(rng.uniform(0.89, 0.98), 3)
            power_w = round(interval_kwh * 1000.0, 2)
            current_amp = round(power_w / max(voltage * pf, 1.0), 3)
            cum_kwh[meter.id] += interval_kwh

            if meter.feeder_id in feeder_totals:
                feeder_totals[meter.feeder_id] += interval_kwh

            step_consumer_rows.append((meter, voltage, current_amp, power_w, interval_kwh, pf, cum_kwh[meter.id]))

        # Step 2: store feeder totals first (with technical + potential unaccounted loss on one feeder)
        for f in feeders:
            f_interval = round(feeder_totals[f.id] * rng.uniform(1.02, 1.05), 4)
            if h == 4 and f.meter_code == "SIM-FDR-SOUTH":
                f_interval = round(f_interval * 1.32, 4)  # Feeder discrepancy
            cum_kwh[f.id] += f_interval
            f_power = round(f_interval * 1000.0, 2)
            db.add(
                EnergyReading(
                    meter_id=f.id,
                    voltage=231.5,
                    current_amp=round(f_power / 231.5, 3),
                    power_w=f_power,
                    energy_kwh=round(cum_kwh[f.id], 4),
                    interval_kwh=f_interval,
                    power_factor=0.96,
                    frequency_hz=50.0,
                    data_source="simulation",
                    measurement_type="simulated",
                    recorded_at=ts,
                )
            )
            f.last_communication_at = ts
        await db.flush()

        # Step 3: process consumer readings through anomaly pipeline (no alerts for older >12h backfill)
        for meter, voltage, current_amp, power_w, interval_kwh, pf, total_kwh in step_consumer_rows:
            await process_and_store_reading(
                db,
                meter=meter,
                voltage=voltage,
                current_amp=current_amp,
                power_w=power_w,
                energy_kwh=total_kwh,
                interval_kwh=interval_kwh,
                power_factor=pf,
                frequency_hz=round(rng.uniform(49.88, 50.12), 2),
                data_source="simulation",
                measurement_type="simulated",
                recorded_at=ts,
                create_alerts=(h <= 8),
            )

    # Ensure at least one initial inspection case exists for workflow demonstration
    await db.flush()
    top_anomaly = (
        await db.execute(
            select(AnomalyResult)
            .where(AnomalyResult.data_source == "simulation")
            .order_by(desc(AnomalyResult.anomaly_score))
            .limit(1)
        )
    ).scalar_one_or_none()
    if top_anomaly:
        existing_insp = (await db.execute(select(Inspection).limit(1))).scalar_one_or_none()
        if existing_insp is None:
            db.add(
                Inspection(
                    case_code="INSP-SIM-001",
                    consumer_id=top_anomaly.consumer_id,
                    meter_id=top_anomaly.meter_id,
                    anomaly_id=top_anomaly.id,
                    assigned_inspector_name="Unassigned",
                    investigation_notes="Auto-queued from simulation anomaly indicator for routine verification.",
                    inspection_status="Pending",
                    data_source="simulation",
                )
            )

    await db.commit()


async def run_simulation_tick(db: AsyncSession) -> Dict[str, Any]:
    """Generate one live simulation cycle across all simulation meters."""
    settings = await get_or_create_sim_settings(db)
    if settings.operating_mode != "simulation":
        return {"skipped": True, "reason": "Operating mode is set to Live IoT Mode"}

    meters = await ensure_simulation_topology(db)
    consumers = {
        c.id: c
        for c in (await db.execute(select(Consumer).where(Consumer.record_source == "simulation"))).scalars().all()
    }
    feeders = [m for m in meters if m.meter_type == "feeder"]
    consumer_meters = [m for m in meters if m.meter_type == "consumer"]

    now = datetime.now(timezone.utc)
    rng = random.SystemRandom()
    generated_readings = 0
    generated_anomalies = 0
    generated_alerts = 0
    feeder_sums: Dict[Any, float] = {f.id: 0.0 for f in feeders}
    pending_consumer_data = []

    for meter in consumer_meters:
        # Simulate occasional communication dropout
        if rng.random() < settings.disconnect_probability or (
            settings.active_scenario == "comms_dropout" and rng.random() < 0.35
        ):
            meter.status = "Offline"
            meter.communication_failures += 1
            meter.missing_readings_count += 1
            if rng.random() < 0.45:
                db.add(
                    Alert(
                        meter_id=meter.id,
                        consumer_id=meter.consumer_id,
                        category="Unexpected meter disconnection",
                        priority="Medium",
                        title=f"Simulated Disconnection Alert ({meter.meter_code})",
                        message=f"Meter {meter.meter_code} missed scheduled simulation telemetry heartbeat.",
                        data_source="simulation",
                    )
                )
                generated_alerts += 1
            continue

        last_reading = (
            await db.execute(
                select(EnergyReading)
                .where(EnergyReading.meter_id == meter.id, EnergyReading.data_source == "simulation")
                .order_by(desc(EnergyReading.recorded_at))
                .limit(1)
            )
        ).scalar_one_or_none()
        prev_cum = last_reading.energy_kwh if last_reading else 100.0

        consumer = consumers.get(meter.consumer_id)
        ctype = consumer.connection_type if consumer else "Residential"
        base_kw = _base_kw_for_connection(ctype, now.hour)
        interval_kwh = round(max(0.06, base_kw * rng.uniform(0.88, 1.14)), 4)

        # Scenario or probabilistic anomaly generation
        if rng.random() < settings.anomaly_probability:
            scenario = settings.active_scenario
            if scenario == "bypass_drop" or (scenario == "normal_mixed" and rng.random() < 0.4):
                interval_kwh = round(max(0.01, base_kw * 0.12), 4)
            elif scenario == "night_spike":
                interval_kwh = round(base_kw * 3.1, 4)
            else:
                interval_kwh = round(base_kw * rng.uniform(2.35, 3.2), 4)

        voltage = round(rng.uniform(224.0, 237.5), 2)
        pf = round(rng.uniform(0.87, 0.99), 3)
        power_w = round(interval_kwh * 1000.0, 2)
        current_amp = round(power_w / max(voltage * pf, 1.0), 3)
        cum_kwh = round(prev_cum + interval_kwh, 4)

        if meter.feeder_id in feeder_sums:
            feeder_sums[meter.feeder_id] += interval_kwh

        pending_consumer_data.append((meter, voltage, current_amp, power_w, interval_kwh, pf, cum_kwh))

    # Update upstream feeders first
    for f in feeders:
        last_f = (
            await db.execute(
                select(EnergyReading)
                .where(EnergyReading.meter_id == f.id, EnergyReading.data_source == "simulation")
                .order_by(desc(EnergyReading.recorded_at))
                .limit(1)
            )
        ).scalar_one_or_none()
        prev_f_cum = last_f.energy_kwh if last_f else 500.0
        extra_mismatch = 0.30 if settings.active_scenario == "feeder_mismatch" else 0.0
        f_interval = round(feeder_sums[f.id] * (1.0 + settings.feeder_loss_ratio + extra_mismatch), 4)
        f_power = round(f_interval * 1000.0, 2)
        db.add(
            EnergyReading(
                meter_id=f.id,
                voltage=231.0,
                current_amp=round(f_power / 231.0, 3),
                power_w=f_power,
                energy_kwh=round(prev_f_cum + f_interval, 4),
                interval_kwh=f_interval,
                power_factor=0.96,
                frequency_hz=50.0,
                data_source="simulation",
                measurement_type="simulated",
                recorded_at=now,
            )
        )
        f.last_communication_at = now
        f.status = "Online"
    await db.flush()

    for meter, voltage, current_amp, power_w, interval_kwh, pf, cum_kwh in pending_consumer_data:
        _, anomaly, alert, _ = await process_and_store_reading(
            db,
            meter=meter,
            voltage=voltage,
            current_amp=current_amp,
            power_w=power_w,
            energy_kwh=cum_kwh,
            interval_kwh=interval_kwh,
            power_factor=pf,
            frequency_hz=round(rng.uniform(49.85, 50.15), 2),
            data_source="simulation",
            measurement_type="simulated",
            recorded_at=now,
            create_alerts=True,
        )
        generated_readings += 1
        if anomaly is not None:
            generated_anomalies += 1
        if alert is not None:
            generated_alerts += 1

    await db.commit()
    return {
        "skipped": False,
        "generated_readings": generated_readings,
        "generated_anomalies": generated_anomalies,
        "generated_alerts": generated_alerts,
        "timestamp": now.isoformat(),
    }


async def inject_simulation_anomaly(
    db: AsyncSession,
    *,
    anomaly_kind: str,
    meter_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Manually inject a specific abnormal pattern in Simulation Mode."""
    meters = await ensure_simulation_topology(db)
    consumer_meters = [m for m in meters if m.meter_type == "consumer"]
    target: Optional[Meter] = None
    if meter_id:
        for m in consumer_meters:
            if str(m.id) == meter_id or m.meter_code == meter_id:
                target = m
                break
    if target is None:
        target = consumer_meters[0]

    now = datetime.now(timezone.utc)
    if anomaly_kind == "comm_failure":
        target.status = "Offline"
        target.communication_failures += 1
        target.missing_readings_count += 1
        alert = Alert(
            meter_id=target.id,
            consumer_id=target.consumer_id,
            category="Communication failure",
            priority="High",
            title=f"Simulated Communication Failure ({target.meter_code})",
            message="Manual simulation injected a sustained telemetry dropout on this meter.",
            data_source="simulation",
        )
        db.add(alert)
        await db.commit()
        return {"meter_code": target.meter_code, "anomaly_kind": anomaly_kind, "alert_id": str(alert.id)}

    last = (
        await db.execute(
            select(EnergyReading)
            .where(EnergyReading.meter_id == target.id, EnergyReading.data_source == "simulation")
            .order_by(desc(EnergyReading.recorded_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    prev_cum = last.energy_kwh if last else 150.0
    baseline = last.interval_kwh if (last and last.interval_kwh) else 1.2

    feeder_override = None
    ts = now
    if anomaly_kind == "sudden_spike":
        interval_kwh = round(max(3.8, baseline * 3.5), 4)
    elif anomaly_kind == "unexplained_drop":
        interval_kwh = 0.03
    elif anomaly_kind == "night_anomaly":
        interval_kwh = round(max(3.2, baseline * 3.2), 4)
        ts = now.replace(hour=2, minute=15)
    elif anomaly_kind == "feeder_mismatch":
        interval_kwh = round(max(0.4, baseline * 0.6), 4)
        feeder_override = round(interval_kwh * 2.4, 4)
    else:
        interval_kwh = round(baseline * 2.8, 4)

    voltage = 231.4
    pf = 0.93
    power_w = round(interval_kwh * 1000.0, 2)
    current_amp = round(power_w / (voltage * pf), 3)

    reading, anomaly, alert, outcome = await process_and_store_reading(
        db,
        meter=target,
        voltage=voltage,
        current_amp=current_amp,
        power_w=power_w,
        energy_kwh=round(prev_cum + interval_kwh, 4),
        interval_kwh=interval_kwh,
        power_factor=pf,
        frequency_hz=50.02,
        feeder_energy_kwh=feeder_override,
        data_source="simulation",
        measurement_type="simulated",
        recorded_at=ts,
        create_alerts=True,
    )
    await db.commit()
    return {
        "meter_code": target.meter_code,
        "anomaly_kind": anomaly_kind,
        "reading_id": str(reading.id),
        "anomaly_id": str(anomaly.id) if anomaly else None,
        "alert_id": str(alert.id) if alert else None,
        "anomaly_score": outcome.anomaly_score,
        "risk_category": outcome.risk_category,
    }

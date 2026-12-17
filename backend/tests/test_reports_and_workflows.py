"""Tests for Analytics, CSV/PDF Report generation, Alerts, and Inspection workflows."""

import pytest

from tests.conftest import login_as


@pytest.mark.asyncio
async def test_reports_csv_and_pdf_generation(client):
    viewer_hdrs = await login_as(client, "viewer@gridguard.ai", "GridGuardView!2026")

    for rtype in ("daily", "consumer", "meter", "anomaly", "inspection"):
        prev = await client.get(
            f"/api/v1/reports/preview?report_type={rtype}&mode=simulation",
            headers=viewer_hdrs,
        )
        assert prev.status_code == 200

    csv_res = await client.get(
        "/api/v1/reports/export?report_type=anomaly&format=csv&mode=simulation",
        headers=viewer_hdrs,
    )
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "GRIDGUARD AI REPORT" in csv_res.text

    pdf_res = await client.get(
        "/api/v1/reports/export?report_type=daily&format=pdf&mode=simulation",
        headers=viewer_hdrs,
    )
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-1.4")
    assert b"%%EOF" in pdf_res.content


@pytest.mark.asyncio
async def test_inspection_and_alert_workflow(client):
    op_hdrs = await login_as(client, "operator@gridguard.ai", "GridGuardOper!2026")
    insp_hdrs = await login_as(client, "inspector@gridguard.ai", "GridGuardInsp!2026")
    admin_hdrs = await login_as(client, "admin@gridguard.ai", "GridGuardAdmin!2026")

    # Get alerts & link one to an inspection
    alerts_res = await client.get("/api/v1/alerts?mode=simulation", headers=op_hdrs)
    assert alerts_res.status_code == 200
    alerts = alerts_res.json()["items"]
    assert len(alerts) >= 1
    alert_id = alerts[0]["id"]

    link_res = await client.post(f"/api/v1/alerts/{alert_id}/link-inspection", headers=op_hdrs)
    assert link_res.status_code == 200
    insp_id = link_res.json()["inspection_id"]

    # Mark alert read & resolved
    upd_alert = await client.patch(
        f"/api/v1/alerts/{alert_id}",
        headers=op_hdrs,
        json={"is_read": True, "is_resolved": True},
    )
    assert upd_alert.status_code == 200
    assert upd_alert.json()["is_resolved"] is True

    # Inspector submits findings on unassigned/assigned inspection
    sub_res = await client.patch(
        f"/api/v1/inspections/{insp_id}",
        headers=insp_hdrs,
        json={
            "inspection_status": "Resolved",
            "final_findings": "Verified loose CT terminal; consumer meter re-sealed.",
            "evidence_references": [{"reference": "SEAL-IMG-104"}],
        },
    )
    assert sub_res.status_code == 200
    assert sub_res.json()["inspection_status"] == "Resolved"

    # Admin reviews and approves
    rev_res = await client.patch(
        f"/api/v1/inspections/{insp_id}",
        headers=admin_hdrs,
        json={"approve_review": True},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["reviewed_by"] is not None


@pytest.mark.asyncio
async def test_analytics_periods_and_energy_classification(client):
    viewer_hdrs = await login_as(client, "viewer@gridguard.ai", "GridGuardView!2026")
    for period in ("daily", "weekly", "monthly", "yearly"):
        res = await client.get(
            f"/api/v1/analytics?mode=simulation&period={period}",
            headers=viewer_hdrs,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["energy_classification"] == "simulated"
        assert "peak_hours" in data
        assert len(data["peak_hours"]) == 24

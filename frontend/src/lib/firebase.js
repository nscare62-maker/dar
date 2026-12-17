import { initializeApp, getApps } from "firebase/app";
import { getAnalytics, isSupported as isAnalyticsSupported } from "firebase/analytics";
import { getAuth } from "firebase/auth";
import { getDatabase } from "firebase/database";
import { collection, getFirestore, limit, onSnapshot, query } from "firebase/firestore";

const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY || "",
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN || "",
  databaseURL: import.meta.env.VITE_FIREBASE_DATABASE_URL || "",
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID || "",
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET || "",
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID || "",
  appId: import.meta.env.VITE_FIREBASE_APP_ID || "",
  measurementId: import.meta.env.VITE_FIREBASE_MEASUREMENT_ID || "",
};

export const isFirebaseConfigured = Boolean(
  firebaseConfig.apiKey && firebaseConfig.projectId
);

export const firebaseApp = isFirebaseConfigured
  ? getApps().length
    ? getApps()[0]
    : initializeApp(firebaseConfig)
  : null;

export const firebaseAuth = firebaseApp ? getAuth(firebaseApp) : null;
export const firestoreDb = firebaseApp ? getFirestore(firebaseApp) : null;
export const realtimeDb =
  firebaseApp && firebaseConfig.databaseURL ? getDatabase(firebaseApp) : null;

export let firebaseAnalytics = null;
if (firebaseApp && firebaseConfig.measurementId && typeof window !== "undefined") {
  isAnalyticsSupported()
    .then((supported) => {
      if (supported) {
        firebaseAnalytics = getAnalytics(firebaseApp);
      }
    })
    .catch(() => {
      // Ignore analytics init failures in headless/restricted environments
    });
}

/**
 * Subscribe to Cloud Firestore collection updates when Firebase is configured.
 * Falls back safely to FastAPI polling when Firestore is unconfigured or offline.
 */
export function subscribeToRealtimeCollections(collections, onEvent) {
  if (!firestoreDb) return () => {};

  const unsubscribers = collections.map((colName) => {
    const q = query(collection(firestoreDb, colName), limit(5));
    let initialSnapshot = true;
    return onSnapshot(
      q,
      () => {
        if (initialSnapshot) {
          initialSnapshot = false;
          return;
        }
        onEvent(colName);
      },
      () => {
        // Ignore listener permission/offline errors so polling fallback stays seamless
      }
    );
  });

  return () => {
    unsubscribers.forEach((unsub) => {
      try {
        unsub();
      } catch {
        // ignore cleanup errors
      }
    });
  };
}

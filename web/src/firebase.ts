// Firebase app from the VITE_FIREBASE_* values only (web/.env; nothing hard-coded).

import { type FirebaseApp, type FirebaseOptions, initializeApp } from "firebase/app";

const REQUIRED = {
  apiKey: "VITE_FIREBASE_API_KEY",
  authDomain: "VITE_FIREBASE_AUTH_DOMAIN",
  projectId: "VITE_FIREBASE_PROJECT_ID",
  appId: "VITE_FIREBASE_APP_ID",
} as const;

/** Build the Firebase options from env values; throws naming every missing variable. */
export function firebaseOptions(env: Record<string, string | undefined>): FirebaseOptions {
  const missing = Object.values(REQUIRED).filter((name) => !env[name]);
  if (missing.length > 0) {
    throw new Error(`Missing in web/.env: ${missing.join(", ")}`);
  }
  return {
    apiKey: env[REQUIRED.apiKey] ?? "",
    authDomain: env[REQUIRED.authDomain] ?? "",
    projectId: env[REQUIRED.projectId] ?? "",
    appId: env[REQUIRED.appId] ?? "",
  };
}

let app: FirebaseApp | null = null;

/** The one Firebase app of the page. */
export function firebaseApp(): FirebaseApp {
  app ??= initializeApp(firebaseOptions(import.meta.env as Record<string, string | undefined>));
  return app;
}

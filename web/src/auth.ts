// Google sign-in through the Firebase Auth SDK, behind a small port the page and tests use.
// The SDK owns persistence (its own IndexedDB storage): this code never stores, logs or puts
// a token in a URL. Any Google account can sign in; the relay verifies every token.

import type { FirebaseApp } from "firebase/app";
import {
  GoogleAuthProvider,
  connectAuthEmulator,
  getAuth,
  onAuthStateChanged,
  signInWithPopup,
  signOut,
} from "firebase/auth";

/** What the page may show about the signed-in user (never logged). */
export interface SignedInUser {
  label: string;
}

export interface AuthPort {
  signIn(): Promise<void>;
  signOut(): Promise<void>;
  /** Called with the current user now and on every change; returns an unsubscribe. */
  onChange(listener: (user: SignedInUser | null) => void): () => void;
  /** A valid ID token for `start` (forceRefresh after a 4401); throws when signed out. */
  idToken(forceRefresh?: boolean): Promise<string>;
}

export class SignedOutError extends Error {
  constructor() {
    super("Not signed in.");
  }
}

/** The real port: Firebase Auth with Google, plus the Auth emulator in dev if configured. */
export function firebaseAuth(app: FirebaseApp, emulatorHost?: string): AuthPort {
  const auth = getAuth(app);
  if (emulatorHost) connectAuthEmulator(auth, `http://${emulatorHost}`, { disableWarnings: true });
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({ prompt: "select_account" }); // let reviewers pick any account
  return {
    async signIn() {
      await signInWithPopup(auth, provider);
    },
    async signOut() {
      await signOut(auth);
    },
    onChange(listener) {
      return onAuthStateChanged(auth, (user) =>
        listener(user ? { label: user.displayName || user.email || "Signed in" } : null),
      );
    },
    async idToken(forceRefresh = false) {
      const user = auth.currentUser;
      if (!user) throw new SignedOutError();
      return user.getIdToken(forceRefresh);
    },
  };
}

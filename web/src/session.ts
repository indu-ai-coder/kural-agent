// A relay session that needs a signed-in user (T15).
// - Every connect (and reconnect) asks Firebase for a valid ID token; nothing caches it here.
// - The relay closes with 4401 when it rejects the token: force-refresh it and retry once.
//   If that fails too, sign out and send the user back to the sign-in screen.

import { type AuthPort, SignedOutError } from "./auth";
import type { RelayClient } from "./ws";

export const SIGN_IN_AGAIN = "Your sign-in could not be verified (4401). Please sign in again.";

export interface SessionHooks {
  /** The relay rejected the token twice: show the sign-in screen with this message. */
  onAuthFailed(message: string): void;
  /** Any other close (session ended, network, relay error). */
  onClosed(code: number, reason: string): void;
}

export class AuthedSession {
  private retried = false;
  private stopped = false;

  constructor(
    private readonly auth: AuthPort,
    private readonly client: RelayClient,
    private readonly hooks: SessionHooks,
    private readonly clientInfo?: { ua: string; lang_hint: string },
  ) {
    client.on("ready", () => {
      this.retried = false; // a later 4401 (e.g. a token expiring mid-session) gets its own retry
    });
    client.onClose((code, reason) => void this.closed(code, reason));
  }

  /** Connect with a valid token; throws SignedOutError when nobody is signed in. */
  async start(): Promise<void> {
    this.stopped = false;
    this.retried = false;
    await this.connect(false);
  }

  /** The user pressed Stop: no retries after this. */
  stop(): void {
    this.stopped = true;
    this.client.stop();
  }

  private async connect(forceRefresh: boolean): Promise<void> {
    const token = await this.auth.idToken(forceRefresh);
    this.client.connect(token, this.clientInfo);
  }

  private async closed(code: number, reason: string): Promise<void> {
    if (code === 4401 && !this.stopped) {
      if (!this.retried) {
        this.retried = true;
        try {
          await this.connect(true);
          return;
        } catch (err) {
          if (!(err instanceof SignedOutError)) throw err;
        }
      }
      await this.auth.signOut().catch(() => undefined);
      this.hooks.onAuthFailed(SIGN_IN_AGAIN);
      return;
    }
    this.hooks.onClosed(code, reason);
  }
}

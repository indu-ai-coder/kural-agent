import { describe, expect, it } from "vitest";

import { type AuthPort, SignedOutError, type SignedInUser } from "./auth";
import { firebaseOptions } from "./firebase";
import { AuthedSession, SIGN_IN_AGAIN } from "./session";
import { type PlayerPort, RelayClient, type WebSocketLike } from "./ws";

class FakeSocket implements WebSocketLike {
  binaryType: BinaryType = "blob";
  readyState = 0;
  onopen: ((ev: Event) => unknown) | null = null;
  onmessage: ((ev: MessageEvent) => unknown) | null = null;
  onclose: ((ev: CloseEvent) => unknown) | null = null;
  onerror: ((ev: Event) => unknown) | null = null;
  sent: string[] = [];
  send(data: string | ArrayBuffer): void {
    if (typeof data === "string") this.sent.push(data);
  }
  close(): void {
    this.readyState = 3;
  }
  open(): void {
    this.readyState = 1;
    this.onopen?.({} as Event);
  }
  closeWith(code: number): void {
    this.readyState = 3;
    this.onclose?.({ code } as CloseEvent);
  }
}

class FakeAuth implements AuthPort {
  user: SignedInUser | null = { label: "Reviewer" };
  tokens: string[] = [];
  refreshes = 0;
  signedOut = 0;
  private n = 0;
  async signIn(): Promise<void> {}
  async signOut(): Promise<void> {
    this.signedOut += 1;
    this.user = null;
  }
  onChange(listener: (user: SignedInUser | null) => void): () => void {
    listener(this.user);
    return () => undefined;
  }
  async idToken(forceRefresh = false): Promise<string> {
    if (!this.user) throw new SignedOutError();
    if (forceRefresh) this.refreshes += 1;
    this.n += 1;
    const token = `tok-${this.n}${forceRefresh ? "-fresh" : ""}`;
    this.tokens.push(token);
    return token;
  }
}

const player: PlayerPort = { enqueue: () => undefined, interrupt: () => undefined };
const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

function setup(auth = new FakeAuth()) {
  const sockets: FakeSocket[] = [];
  const log: string[] = [];
  const client = new RelayClient({
    url: "ws://relay/ws",
    player,
    createSocket: () => {
      const s = new FakeSocket();
      sockets.push(s);
      return s;
    },
    onSend: (msg) => log.push(JSON.stringify(msg)), // what the page's event log shows
  });
  client.on("ready", (e) => log.push(JSON.stringify(e)));
  const events: string[] = [];
  const session = new AuthedSession(auth, client, {
    onAuthFailed: (m) => events.push(`auth-failed: ${m}`),
    onClosed: (code) => events.push(`closed ${code}`),
  });
  const startOf = (i: number) => JSON.parse(sockets[i]?.sent[0] ?? "{}") as { id_token?: string };
  return { auth, client, session, sockets, log, events, startOf };
}

describe("AuthedSession", () => {
  it("signed out → start is blocked and nothing connects", async () => {
    const auth = new FakeAuth();
    auth.user = null;
    const { session, sockets } = setup(auth);
    await expect(session.start()).rejects.toBeInstanceOf(SignedOutError);
    expect(sockets).toHaveLength(0);
  });

  it("start carries the token from getIdToken", async () => {
    const { session, sockets, startOf } = setup();
    await session.start();
    sockets[0]?.open();
    expect(startOf(0)).toMatchObject({ type: "start", id_token: "tok-1" });
  });

  it("4401 → one forced refresh and one retry, then back to sign-in", async () => {
    const { auth, session, sockets, events, startOf } = setup();
    await session.start();
    sockets[0]?.open();
    sockets[0]?.closeWith(4401);
    await tick();
    expect(auth.refreshes).toBe(1);
    sockets[1]?.open();
    expect(startOf(1).id_token).toBe("tok-2-fresh");
    sockets[1]?.closeWith(4401); // rejected again
    await tick();
    expect(auth.refreshes).toBe(1); // no second retry
    expect(sockets).toHaveLength(2);
    expect(auth.signedOut).toBe(1);
    expect(events).toEqual([`auth-failed: ${SIGN_IN_AGAIN}`]);
  });

  it("a 4401 after the session was ready gets its own single retry", async () => {
    const { auth, session, sockets } = setup();
    await session.start();
    sockets[0]?.open();
    sockets[0]?.onmessage?.({ data: '{"type":"ready","session_id":"s1"}' } as MessageEvent);
    sockets[0]?.closeWith(4401);
    await tick();
    expect(auth.refreshes).toBe(1);
    expect(sockets).toHaveLength(2);
  });

  it("other closes are reported, not retried; Stop ends without a retry", async () => {
    const { session, sockets, events } = setup();
    await session.start();
    sockets[0]?.open();
    sockets[0]?.closeWith(4500);
    await tick();
    expect(events).toEqual(["closed 4500"]);
    await session.start();
    sockets[1]?.open();
    session.stop();
    sockets[1]?.closeWith(4401);
    await tick();
    expect(sockets).toHaveLength(2);
  });

  it("no token text in the event log", async () => {
    const { session, sockets, log, client, auth } = setup();
    await session.start();
    sockets[0]?.open();
    sockets[0]?.onmessage?.({ data: '{"type":"ready","session_id":"s1"}' } as MessageEvent);
    client.sendText("SVC-88107");
    client.playbackStarted(1, 1000);
    expect(log.length).toBeGreaterThan(1);
    for (const token of auth.tokens) expect(log.join("\n")).not.toContain(token);
  });
});

describe("firebaseOptions", () => {
  it("names every missing variable and nothing is hard-coded", () => {
    expect(() => firebaseOptions({})).toThrow(/VITE_FIREBASE_API_KEY.*VITE_FIREBASE_APP_ID/);
    expect(
      firebaseOptions({
        VITE_FIREBASE_API_KEY: "k",
        VITE_FIREBASE_AUTH_DOMAIN: "d",
        VITE_FIREBASE_PROJECT_ID: "p",
        VITE_FIREBASE_APP_ID: "a",
      }),
    ).toEqual({ apiKey: "k", authDomain: "d", projectId: "p", appId: "a" });
  });
});

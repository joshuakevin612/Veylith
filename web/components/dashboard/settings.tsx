"use client";

import { useState } from "react";

import { toast } from "@/components/feedback";

import { deleteAccount, loadMe, removeToken, saveToken, signOut } from "@/lib/api/client";
import { useResource } from "@/lib/api/use-resource";

import { BUTTON, CARD, Failure, FIELD, H1, H2, Loading, MUTED, PRIMARY } from "./ui";

const never = () => false;
const SPLIT = `${CARD} grid gap-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)] md:gap-12`;
const PERMISSIONS = [
  "Contents: read",
  "Metadata: read",
  "Webhooks: read and write",
  "Commit statuses: read and write",
];

export function Settings() {
  const { data: me, error, reload } = useResource(loadMe, "", never);
  const [token, setToken] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [working, setWorking] = useState(false);
  const [failure, setFailure] = useState("");
  if (!me) return error ? <Failure error={error} retry={reload} /> : <Loading />;

  async function act(action: () => Promise<unknown>, done?: string) {
    setWorking(true);
    setFailure("");
    try {
      await action();
      if (done) toast(done);
      reload();
    } catch (e) {
      setFailure((e as Error).message);
    } finally {
      setWorking(false);
    }
  }

  // A full page load drops everything the signed-in pages held.
  const leave = (action: () => Promise<void>) =>
    act(async () => {
      await action();
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign("/");
    });

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className={H1}>Settings</h1>
          <p className={`${MUTED} mt-2`}>Signed in as {me.login}</p>
        </div>
        <button type="button" className={BUTTON} disabled={working} onClick={() => leave(signOut)}>
          Sign out everywhere
        </button>
      </header>
      {failure && <p role="alert" className="text-sm text-porcelain">{failure}</p>}

      <section className={SPLIT}>
        <div className="flex flex-col gap-3">
          <h2 className={H2}>Your own GitHub token</h2>
          <p className={MUTED}>Optional. It limits what Veylith uses; signing in still grants the same access.</p>
        </div>
        <div className="flex flex-col gap-4">
          <p className={MUTED}>Fine-grained token permissions:</p>
          <ul className={`${MUTED} list-disc pl-5`}>
            {PERMISSIONS.map((p) => <li key={p}>{p}</li>)}
          </ul>
          <p className="text-sm font-medium">{me.has_personal_token ? "A token is saved." : "No token saved."}</p>
          <form className="flex flex-wrap gap-2" onSubmit={(e) => {
            e.preventDefault();
            act(async () => {
              await saveToken(token.trim());
              setToken("");
            }, "Token saved");
          }}>
            <input type="password" autoComplete="off" aria-label="Personal access token" maxLength={255}
              placeholder="github_pat_…" value={token} onChange={(e) => setToken(e.target.value)}
              className={`${FIELD} min-w-52 flex-1`} />
            <button type="submit" className={PRIMARY} disabled={working || !token.trim()}>
              {me.has_personal_token ? "Replace token" : "Add token"}
            </button>
            {me.has_personal_token && (
              <button type="button" className={BUTTON} disabled={working} onClick={() => act(removeToken, "Token removed")}>
                Remove token
              </button>
            )}
          </form>
        </div>
      </section>

      <section className={SPLIT}>
        <h2 className={H2}>Delete account</h2>
        <div className="flex flex-col items-start gap-4">
          <p className={MUTED}>
            Removes your account, repositories, scans and findings. This cannot be undone. Veylith
            also tries to remove its webhooks and GitHub authorisation; check GitHub afterwards.
          </p>
          {deleting ? (
            <div className="flex flex-wrap items-center gap-2">
              <label className="flex flex-wrap items-center gap-2 text-sm">
                Type {me.login} to confirm
                <input value={confirmation} onChange={(e) => setConfirmation(e.target.value)} className={FIELD} />
              </label>
              <button type="button" className={`${BUTTON}`} disabled={working || confirmation !== me.login}
                onClick={() => leave(deleteAccount)}>
                Delete my account
              </button>
              <button type="button" className={BUTTON} onClick={() => setDeleting(false)}>Cancel</button>
            </div>
          ) : (
            <button type="button" className={`${BUTTON}`} onClick={() => setDeleting(true)}>
              Delete account…
            </button>
          )}
        </div>
      </section>
    </div>
  );
}

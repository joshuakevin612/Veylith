"use client";

import { useState } from "react";

import { deleteAccount, loadMe, removeToken, saveToken, signOut } from "@/lib/api/client";
import { useResource } from "@/lib/api/use-resource";

import { BUTTON, CARD, Failure, Loading, MUTED } from "./ui";

const never = () => false;
const INPUT = "rounded-md border border-zinc-300 bg-transparent px-3 py-1.5 text-sm dark:border-zinc-700";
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

  async function act(action: () => Promise<unknown>) {
    setWorking(true);
    setFailure("");
    try {
      await action();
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
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="mr-auto text-xl font-semibold">Settings</h1>
        <span className={MUTED}>Signed in as {me.login}</span>
        <button type="button" className={BUTTON} disabled={working} onClick={() => leave(signOut)}>
          Sign out everywhere
        </button>
      </div>
      {failure && <p role="alert" className="text-sm text-red-600">{failure}</p>}

      <section className={`${CARD} flex flex-col gap-3`}>
        <h2 className="text-lg font-semibold">Your own GitHub token</h2>
        <p className={MUTED}>
          Signing in still grants the same access; a token only limits what Veylith uses. Create a
          fine-grained personal access token with these repository permissions:
        </p>
        <ul className={`${MUTED} list-disc pl-5`}>
          {PERMISSIONS.map((p) => <li key={p}>{p}</li>)}
        </ul>
        <p className="text-sm font-medium">{me.has_personal_token ? "A token is saved." : "No token saved."}</p>
        <form className="flex flex-wrap gap-2" onSubmit={(e) => {
          e.preventDefault();
          act(async () => {
            await saveToken(token.trim());
            setToken("");
          });
        }}>
          <input type="password" autoComplete="off" aria-label="Personal access token" maxLength={255}
            placeholder="github_pat_…" value={token} onChange={(e) => setToken(e.target.value)}
            className={`${INPUT} min-w-60 flex-1`} />
          <button type="submit" className={BUTTON} disabled={working || !token.trim()}>
            {me.has_personal_token ? "Replace token" : "Add token"}
          </button>
          {me.has_personal_token && (
            <button type="button" className={BUTTON} disabled={working} onClick={() => act(removeToken)}>
              Remove token
            </button>
          )}
        </form>
      </section>

      <section className={`${CARD} flex flex-col items-start gap-3`}>
        <h2 className="text-lg font-semibold">Delete account</h2>
        <p className={MUTED}>
          Removes your account, repositories, scans and findings. This cannot be undone. Veylith
          also tries to remove its webhooks and GitHub authorisation; check GitHub afterwards.
        </p>
        {deleting ? (
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex flex-wrap items-center gap-2 text-sm">
              Type {me.login} to confirm
              <input value={confirmation} onChange={(e) => setConfirmation(e.target.value)} className={INPUT} />
            </label>
            <button type="button" className={`${BUTTON} text-red-600`} disabled={working || confirmation !== me.login}
              onClick={() => leave(deleteAccount)}>
              Delete my account
            </button>
            <button type="button" className={BUTTON} onClick={() => setDeleting(false)}>Cancel</button>
          </div>
        ) : (
          <button type="button" className={`${BUTTON} text-red-600`} onClick={() => setDeleting(true)}>
            Delete account…
          </button>
        )}
      </section>
    </div>
  );
}

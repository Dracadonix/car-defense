"use client";
import { Button } from "@dealerdefense/shared-ui";
import { useEffect } from "react";

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => { console.error(error); }, [error]);
  return <main className="mx-auto max-w-lg px-5 py-20" role="alert"><h1 className="text-3xl">This page stopped working</h1><p className="mt-2 text-muted">Nothing you saved is lost, and no message was sent because of this.{error.digest ? ` Reference: ${error.digest}` : ""}</p><Button className="mt-6" onClick={reset}>Try again</Button></main>;
}

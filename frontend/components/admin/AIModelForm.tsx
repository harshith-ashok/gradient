"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import type { components } from "@/lib/api-client/schema";
import { useToast } from "@/components/Toast";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

type Config = components["schemas"]["AIConfigOut"];
type Provider = components["schemas"]["ProviderInfo"];
type Health = components["schemas"]["AIHealth"];
type ProviderId = Provider["id"];

type Draft = { provider: ProviderId; base_url: string; text_model: string; vision_model: string; embed_model: string };

const SELF_HOSTED_URL: Partial<Record<ProviderId, string>> = {
  ollama: "http://localhost:11434",
  openai_compatible: "http://localhost:8000/v1",
};

function draftFor(cfg: Config, p: Provider): Draft {
  if (p.id === cfg.provider) {
    return { provider: p.id, base_url: cfg.base_url, text_model: cfg.text_model, vision_model: cfg.vision_model, embed_model: cfg.embed_model };
  }
  return {
    provider: p.id, base_url: p.needs_url ? SELF_HOSTED_URL[p.id] ?? "" : "",
    text_model: p.suggested.text, vision_model: p.suggested.vision, embed_model: p.suggested.embed,
  };
}

export function AIModelForm({ initial }: { initial: Config }) {
  const router = useRouter();
  const toast = useToast();
  const [cfg, setCfg] = useState(initial);
  const providers = cfg.providers;
  const current = providers.find((p) => p.id === cfg.provider) ?? providers[0];
  const [draft, setDraft] = useState<Draft>(() => draftFor(cfg, current));
  const [apiKey, setApiKey] = useState(""); // blank = keep the saved key
  const [removeKey, setRemoveKey] = useState(false);
  const [models, setModels] = useState<string[] | null>(null);
  const [loadingModels, setLoadingModels] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);
  const [busy, setBusy] = useState<"test" | "save" | null>(null);

  const p = providers.find((x) => x.id === draft.provider)!;
  const key = cfg.keys[p.id];
  const keyField = p.needs_key || p.id === "openai_compatible";
  const set = (change: Partial<Draft>) => { setDraft({ ...draft, ...change }); setHealth(null); };

  function pick(next: Provider) {
    setDraft(draftFor(cfg, next));
    setApiKey("");
    setRemoveKey(false);
    setModels(null);
    setHealth(null);
  }

  const keyBody = () => (removeKey ? "" : apiKey.trim() ? apiKey.trim() : null);

  async function loadModels() {
    setLoadingModels(true);
    const { data, error } = await api.POST("/api/v1/admin/ai/models", {
      body: { provider: draft.provider, base_url: draft.base_url, api_key: apiKey.trim() || null },
    });
    setLoadingModels(false);
    if (error || !data) return toast(errorMessage(error), "error");
    setModels(data.models);
    if (!data.models.length) toast("The provider returned no models.", "error");
  }

  async function test() {
    setBusy("test");
    const { data, error } = await api.POST("/api/v1/admin/ai/test", { body: { ...draft, api_key: apiKey.trim() || null } });
    setBusy(null);
    if (error || !data) return toast(errorMessage(error), "error");
    setHealth(data);
  }

  async function save() {
    setBusy("save");
    const { data, error } = await api.PUT("/api/v1/admin/ai", { body: { ...draft, api_key: keyBody() } });
    setBusy(null);
    if (error || !data) return toast(errorMessage(error), "error");
    setCfg(data);
    setApiKey("");
    setRemoveKey(false);
    toast(`Now using ${p.label} · ${data.text_model}. New AI jobs use it straight away.`, "success");
    router.refresh();
  }

  const listId = (f: string) => `models-${f}`;
  const modelField = (field: "text_model" | "vision_model" | "embed_model", label: string, hint: string) => (
    <div className="space-y-1.5">
      <Label htmlFor={field}>{label}</Label>
      <Input id={field} value={draft[field]} list={models ? listId(field) : undefined}
        onChange={(e) => set({ [field]: e.target.value })} placeholder={field === "text_model" ? "Required" : "Optional"} />
      {models && <datalist id={listId(field)}>{models.map((m) => <option key={m} value={m} />)}</datalist>}
      <p className="text-xs text-muted-foreground">{hint}</p>
    </div>
  );

  return (
    <div className="max-w-[900px] space-y-5">
      <Card className="gap-0 p-6">
        <h2 className="text-xl font-semibold">Provider</h2>
        <p className="mb-4 text-sm text-muted-foreground">
          {cfg.configured ? "Chosen on this page." : "Using the server's environment defaults until you save a choice here."}
        </p>
        <div role="radiogroup" aria-label="Provider" className="grid gap-3 sm:grid-cols-2">
          {providers.map((x) => (
            <button key={x.id} type="button" role="radio" aria-checked={x.id === draft.provider} onClick={() => pick(x)}
              className={cn("rounded-lg border p-4 text-left transition-colors hover:bg-muted",
                x.id === draft.provider && "border-primary ring-1 ring-primary")}>
              <span className="flex items-center justify-between gap-2">
                <span className="font-semibold">{x.label}</span>
                <Badge variant={x.hosted ? "warning" : "secondary"}>{x.hosted ? "Hosted" : "Self-hosted"}</Badge>
              </span>
              <span className="mt-1 block text-sm text-muted-foreground">{x.help}</span>
              {x.id === cfg.provider && cfg.configured && <span className="mt-2 block text-xs font-medium">In use</span>}
            </button>
          ))}
        </div>
        {p.hosted && (
          <Alert className="mt-4 border-warning/30 bg-warning/10 text-warning">
            <b>Content leaves your server.</b> Uploaded syllabi, scanned pages and the course material the AI writes
            are sent to {p.label} to be processed, under their terms and data retention policy.
          </Alert>
        )}
      </Card>

      <Card className="gap-0 space-y-4 p-6">
        <h2 className="text-xl font-semibold">Connection</h2>
        {p.needs_url ? (
          <div className="space-y-1.5">
            <Label htmlFor="base_url">Server URL</Label>
            <Input id="base_url" value={draft.base_url} onChange={(e) => set({ base_url: e.target.value })}
              placeholder={SELF_HOSTED_URL[p.id]} />
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">API endpoint: <code className="text-foreground">{p.url}</code></p>
        )}
        {keyField && (
          <div className="space-y-1.5">
            <Label htmlFor="api_key">API key{p.needs_key ? "" : " (optional)"}</Label>
            <Input id="api_key" type="password" autoComplete="off" value={apiKey} disabled={removeKey}
              onChange={(e) => { setApiKey(e.target.value); setHealth(null); }}
              placeholder={key?.set ? `Saved key ending ${key.hint} — type to replace it` : "Paste the key"} />
            <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
              {key?.source === "environment" && <span>Using the key from the server environment (ending {key.hint}). A key saved here takes precedence.</span>}
              {key?.source === "saved" && (
                <label className="flex items-center gap-1.5">
                  <input type="checkbox" checked={removeKey} onChange={(e) => setRemoveKey(e.target.checked)} />
                  Remove the saved key
                </label>
              )}
              {key?.unreadable && <span className="text-destructive">The saved key can no longer be read (the server secret changed). Enter it again.</span>}
              <span>Keys are stored encrypted and never shown again.</span>
            </div>
          </div>
        )}
      </Card>

      <Card className="gap-0 space-y-4 p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold">Models</h2>
            <p className="text-sm text-muted-foreground">Type a model name, or load the list the provider offers.</p>
          </div>
          <Button type="button" variant="outline" size="sm" onClick={loadModels} disabled={loadingModels}>
            {loadingModels ? "Loading…" : models ? `Reload (${models.length} found)` : "Load available models"}
          </Button>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {modelField("text_model", "Text model", "Topics, study material and questions.")}
          {modelField("vision_model", "Vision model", "Reads scanned and handwritten syllabi. Blank uses the text model.")}
          {p.embeddings
            ? modelField("embed_model", "Embedding model", "Finds relevant syllabus passages. Blank falls back to keyword matching.")
            : <p className="self-center text-sm text-muted-foreground">{p.label} has no embedding model, so syllabus look-ups use keyword matching.</p>}
        </div>
      </Card>

      {health && (
        <Alert className={health.ok ? "border-success/30 bg-success/10 text-success" : "border-destructive/30 bg-destructive/10 text-destructive"}>
          <b>{health.ok ? "Connected." : "Not ready."}</b>{" "}
          {health.error ?? (health.ok ? "The provider answered and the text model is available." : "The provider answered, but the text model was not found.")}
          <ul className="mt-2 flex flex-wrap gap-2">
            {([["Text", health.text_model], ["Vision", health.vision_model], ["Embedding", health.embed_model]] as const)
              .filter(([, m]) => m && m.name)
              .map(([label, m]) => (
                <li key={label}><Badge variant={m!.available ? "success" : "destructive"}>{label}: {m!.name} · {m!.available ? "available" : "not found"}</Badge></li>
              ))}
          </ul>
        </Alert>
      )}

      <div className="flex justify-end gap-2">
        <Button type="button" variant="outline" onClick={test} disabled={busy !== null || !draft.text_model.trim()}>
          {busy === "test" ? "Testing…" : "Test connection"}
        </Button>
        <Button type="button" onClick={save} disabled={busy !== null || !draft.text_model.trim()}>
          {busy === "save" ? "Saving…" : "Save"}
        </Button>
      </div>
    </div>
  );
}

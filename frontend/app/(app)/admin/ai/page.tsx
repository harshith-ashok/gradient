import type { Metadata } from "next";
import { AIModelForm } from "@/components/admin/AIModelForm";
import { PageHeader } from "@/components/PageHeader";
import { serverApi, unwrap } from "@/lib/server-api";

export const metadata: Metadata = { title: "AI model" };
export const dynamic = "force-dynamic";

export default async function AIModelPage() {
  const api = await serverApi();
  const config = unwrap(await api.GET("/api/v1/admin/ai"));
  return (
    <>
      <PageHeader
        crumbs={[{ label: "Students", to: "/admin" }, { label: "AI model" }]}
        eyebrow="Management"
        title="AI model"
        lede="Choose who runs the AI that drafts courses, study material and quizzes, and which models it uses. A change applies to the next AI job."
      />
      <AIModelForm initial={config} />
    </>
  );
}

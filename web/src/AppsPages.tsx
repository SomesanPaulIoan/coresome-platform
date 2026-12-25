import React, { useEffect, useState } from "react";
import {
  AppWindow,
  ArrowRight,
  AudioLines,
  BookOpen,
  Code2,
  GraduationCap,
  Image as ImageIcon,
  MessageSquareText,
  RefreshCw,
} from "lucide-react";
import { apiErrorTitle, formatUsd } from "./api";
import {
  Badge,
  Button,
  Card,
  ErrorState,
  LinkButton,
  LoadingBlock,
  Notice,
  PageHeader,
} from "./components";
import { useApi } from "./hooks";
import type {
  ApplicationCatalogEntry,
  ApplicationCatalogResponse,
} from "./types";

function CategoryIcon({ category }: { category: string }) {
  if (category === "image_video") return <ImageIcon size={19} />;
  if (category === "language_models") return <MessageSquareText size={19} />;
  if (category === "training") return <GraduationCap size={19} />;
  if (category === "audio") return <AudioLines size={19} />;
  if (category === "ai_development") return <Code2 size={19} />;
  return <AppWindow size={19} />;
}

export function AppsCatalogPage() {
  const catalog = useApi<ApplicationCatalogResponse>("/api/v1/public/apps");
  const [category, setCategory] = useState("all");
  useEffect(() => {
    const timer = window.setInterval(catalog.reload, 30_000);
    return () => window.clearInterval(timer);
  }, [catalog.reload]);
  const apps = catalog.data?.apps ?? [];
  const categories = catalog.data?.categories ?? {};
  const visible =
    category === "all" ? apps : apps.filter((app) => app.category === category);
  return (
    <main className="app-page apps-page">
      <div className="app-page-container">
        <PageHeader
          eyebrow="Coresome Apps"
          title="Choose what you want to accomplish."
          description="Explore applications and models for your GPU instance."
          actions={
            <Button variant="secondary" onClick={catalog.reload} disabled={catalog.loading}>
              <RefreshCw size={15} /> Refresh
            </Button>
          }
        />
        <div className="apps-intro">
          <p>
            Choose an application, then select your hardware and review the included resources.
          </p>
          <div>
            <LinkButton to="/gpus" variant="secondary">
              Configure GPU-first <ArrowRight size={15} />
            </LinkButton>
            <LinkButton to="/docs/model-catalog" variant="quiet">
              <BookOpen size={15} /> Browse AI models
            </LinkButton>
          </div>
        </div>
        <div className="app-category-filter" role="group" aria-label="Filter application categories">
          <button type="button" aria-pressed={category === "all"} className={category === "all" ? "active" : ""} onClick={() => setCategory("all")}>All apps</button>
          {Object.entries(categories).map(([id, label]) => (
            <button key={id} type="button" aria-pressed={category === id} className={category === id ? "active" : ""} onClick={() => setCategory(id)}>{label}</button>
          ))}
        </div>
        {catalog.loading && !catalog.data && <LoadingBlock label="Reading application catalog" />}
        {catalog.error && <ErrorState title={apiErrorTitle(catalog.error, "Applications unavailable")} message={catalog.error.message} retry={catalog.reload} />}
        {catalog.data && visible.length === 0 && (
          <Card className="apps-empty"><h2>No applications in this category yet</h2><p>Applications appear only after their images and real GPU workflows pass qualification.</p></Card>
        )}
        {Object.entries(categories).map(([categoryId, label]) => {
          if (category !== "all" && category !== categoryId) return null;
          const members = visible.filter((app) => app.category === categoryId);
          if (!members.length) return null;
          return (
            <section key={categoryId} className="apps-category-section">
              <div className="apps-category-head"><h2>{label}</h2><span>{members.length} application{members.length === 1 ? "" : "s"}</span></div>
              <div className="apps-grid">
                {members.map((app) => <ApplicationCard key={app.id} app={app} />)}
              </div>
            </section>
          );
        })}
        <Notice tone="info" title="Owned infrastructure and published pricing">
          Every application runs on Coresome-owned physical GPUs in Bistrița or Năsăud, Romania. Compute remains invitation-only, and valid invitations activate eligible accounts after email verification. Approved shared base models are read-only and never consume the customer SSD quota.
        </Notice>
      </div>
    </main>
  );
}

function ApplicationCard({ app }: { app: ApplicationCatalogEntry }) {
  const startingConfiguration = app.compatible_configurations
    .filter((configuration) => configuration.available === true)
    .sort((left, right) => left.hourly_usd - right.hourly_usd)[0];
  const params = new URLSearchParams({ app: app.id });
  if (startingConfiguration) {
    params.set("offer", startingConfiguration.offer_id);
    params.set("count", String(startingConfiguration.gpu_count));
  }
  return (
    <article className={`app-card ${app.deployable ? "" : "app-card-unavailable"}`}>
      <div className="app-card-top">
        <span className="app-card-icon"><CategoryIcon category={app.category} /></span>
        <Badge tone={app.deployable ? "green" : app.compatible ? "amber" : "neutral"}>
          {app.deployable ? "Available" : app.compatible ? "Out of capacity" : "Unavailable"}
        </Badge>
      </div>
      <h3>{app.name}</h3>
      <p>{app.summary || app.description}</p>
      {app.models.length > 0 && (
        <div className="app-model-list">
          {app.models.map((model) => (
            <span key={model.id}>{model.name}{model.license ? ` · ${model.license}` : ""}</span>
          ))}
        </div>
      )}
      <div className="app-card-foot">
        <div>
          {app.deployable && app.starting_hourly_usd !== null ? (
              <><strong>From {formatUsd(app.starting_hourly_usd, 4)}/h</strong><small>GPU compute</small></>
          ) : (
            <small className="app-unavailable-reason">{app.disabled_reason || "Unavailable."}</small>
          )}
        </div>
        {app.deployable ? (
          <LinkButton to={`/apps/deploy?${params}`} size="sm">
            Configure <ArrowRight size={14} />
          </LinkButton>
        ) : (
          <Button size="sm" variant="quiet" disabled>Unavailable</Button>
        )}
      </div>
    </article>
  );
}

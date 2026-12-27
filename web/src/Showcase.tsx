import { useState } from "react";
import {
  Button,
  Card,
  Field,
  LoadingBlock,
  Modal,
  Notice,
  PageHeader,
  Stat,
  StatusBadge,
  Tabs,
} from "./components";
export default function Showcase() {
  const [dialog, open] = useState(false);
  const [tab, select] = useState("controls");
  return (
    <main className="page">
      <div className="container narrow">
        <PageHeader
          eyebrow="Internal reference"
          title="Coresome design system"
          description="Use the header switch to compare light and dark themes."
        />
        <Tabs
          active={tab}
          onChange={select}
          tabs={[
            { id: "controls", label: "Controls" },
            { id: "data", label: "Data and feedback" },
          ]}
        />
        {tab === "controls" ? (
          <Card>
            <Field label="Instance name" htmlFor="example">
              <input id="example" placeholder="project-01" />
            </Field>
            <div className="front-actions">
              <Button onClick={() => open(true)}>Open dialog</Button>
              <Button variant="secondary" onClick={() => select("data")}>
                View states
              </Button>
              <Button disabled>Unavailable</Button>
            </div>
            <Modal
              open={dialog}
              onClose={() => open(false)}
              title="Review changes"
            >
              <Button onClick={() => open(false)}>Done</Button>
            </Modal>
          </Card>
        ) : (
          <>
            <div className="stat-grid four">
              {["READY", "STARTING", "STOPPED", "FAILED"].map((s) => (
                <Stat
                  key={s}
                  label="Lifecycle"
                  value={<StatusBadge status={s} />}
                />
              ))}
            </div>
            <Notice tone="info" title="Information">
              Use text to explain each state.
            </Notice>
            <Notice tone="warning">Review required</Notice>
            <Notice tone="danger">Unable to connect</Notice>
            <Notice tone="success">Saved</Notice>
            <LoadingBlock />
          </>
        )}
      </div>
    </main>
  );
}

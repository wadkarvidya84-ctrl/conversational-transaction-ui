import { useEffect, useState } from "react";
import { A2uiSurface } from "@a2ui/react/v0_9";
import {
  MessageProcessor,
  type A2uiClientAction,
  type A2uiMessage,
  type SurfaceModel,
} from "@a2ui/web_core/v0_9";
import { findCatalogConflicts, getFlightCatalog, type FlightCatalogMode } from "../a2ui/catalog";

type FlightSurfaceProps = {
  surfaceId: string;
  messages: A2uiMessage[];
  catalogMode: FlightCatalogMode;
  onAction: (action: A2uiClientAction) => void | Promise<void>;
};

function collectComponentTypes(messages: A2uiMessage[]): string[] {
  const types = new Set<string>();

  for (const message of messages) {
    if (!("updateComponents" in message) || !message.updateComponents) {
      continue;
    }
    for (const component of message.updateComponents.components ?? []) {
      if (typeof component.component === "string") {
        types.add(component.component);
      }
    }
  }

  return [...types];
}

type FlightComponentImplementation = any;


export function FlightSurface({ surfaceId, messages, catalogMode, onAction }: FlightSurfaceProps) {
  const [surfaceError, setSurfaceError] = useState<string | null>(null);
  const [surfaceModel, setSurfaceModel] = useState<SurfaceModel<FlightComponentImplementation> | null>(
    null,
  );
  const catalog = getFlightCatalog(catalogMode);

  useEffect(() => {
    if (messages.length === 0) {
      setSurfaceModel(null);
      setSurfaceError(null);
      return;
    }

    const conflicts = findCatalogConflicts(catalogMode, collectComponentTypes(messages));

    try {
      // A2UI messages are processed against the frontend catalog. This is the
      // client-side half of the contract: unsupported custom component types
      // should be visible immediately instead of falling back to vague text.
      const processor = new MessageProcessor<FlightComponentImplementation>([catalog], onAction);
      processor.processMessages(messages);
      setSurfaceModel(processor.model.getSurface(surfaceId) ?? null);
      setSurfaceError(
        conflicts.length > 0
          ? `Catalog conflict: the frontend registry does not define ${conflicts.join(", ")}.`
          : null,
      );
    } catch (error) {
      setSurfaceModel(null);
      setSurfaceError(error instanceof Error ? error.message : "A2UI surface processing failed.");
    }
  }, [catalog, catalogMode, messages, onAction, surfaceId]);

  return (
    <div className="surface-shell">
      {surfaceError ? <div className="surface-error">{surfaceError}</div> : null}
      {surfaceModel ? (
        <A2uiSurface surface={surfaceModel} />
      ) : (
        null
      )}
    </div>
  );
}

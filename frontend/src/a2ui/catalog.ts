import { basicCatalog } from "@a2ui/react/v0_9";
import { Catalog } from "@a2ui/web_core/v0_9";
import { FlightOfferCard, TravelerStepper, WelcomePromptCard } from "./cards";

export type FlightCatalogMode = "full" | "missingFlightOfferCard";

export const FLIGHT_CONCIERGE_CATALOG_ID =
  "https://declarative-ui.dev/catalogs/flight-concierge-custom-v1.json";

const CUSTOM_COMPONENT_TYPES = ["WelcomePromptCard", "TravelerStepper", "FlightOfferCard"] as const;

type FlightComponentImplementation = any;

function buildBaseCatalog(): Catalog<FlightComponentImplementation> {
  return new Catalog<FlightComponentImplementation>(
    FLIGHT_CONCIERGE_CATALOG_ID,
    [...basicCatalog.components.values(), WelcomePromptCard, TravelerStepper],
    [...basicCatalog.functions.values()],
  );
}

function buildFullCatalog(): Catalog<FlightComponentImplementation> {
  return new Catalog<FlightComponentImplementation>(
    FLIGHT_CONCIERGE_CATALOG_ID,
    [...basicCatalog.components.values(), WelcomePromptCard, TravelerStepper, FlightOfferCard],
    [...basicCatalog.functions.values()],
  );
}

const fullCatalog = buildFullCatalog();
const conflictCatalog = buildBaseCatalog();

export function getFlightCatalog(mode: FlightCatalogMode): Catalog<FlightComponentImplementation> {
  return mode === "missingFlightOfferCard" ? conflictCatalog : fullCatalog;
}

export function findCatalogConflicts(mode: FlightCatalogMode, componentTypes: string[]): string[] {
  const catalog = getFlightCatalog(mode);
  return componentTypes.filter(
    (type) => CUSTOM_COMPONENT_TYPES.includes(type as never) && !catalog.components.has(type),
  );
}

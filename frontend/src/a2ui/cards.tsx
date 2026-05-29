import { createReactComponent } from "@a2ui/react/v0_9";
import { ActionSchema, DynamicNumberSchema, DynamicStringSchema } from "@a2ui/web_core/v0_9";
import { z } from "zod";

const WelcomePromptCardApi = {
  name: "WelcomePromptCard",
  schema: z.object({
    title: DynamicStringSchema,
    message: DynamicStringSchema,
    exampleOne: DynamicStringSchema,
    exampleTwo: DynamicStringSchema,
    weight: z.number().optional(),
  }),
};

const FlightOfferCardApi = {
  name: "FlightOfferCard",
  schema: z.object({
    airline: DynamicStringSchema,
    flightNumber: DynamicStringSchema,
    route: DynamicStringSchema,
    timing: DynamicStringSchema,
    duration: DynamicStringSchema,
    stops: DynamicStringSchema,
    meta: DynamicStringSchema,
    fareBrand: DynamicStringSchema,
    fareBasis: DynamicStringSchema,
    aircraft: DynamicStringSchema,
    baggage: DynamicStringSchema,
    policy: DynamicStringSchema,
    emissions: DynamicStringSchema,
    price: DynamicStringSchema,
    subtotal: DynamicStringSchema,
    cabin: DynamicStringSchema,
    buttonLabel: DynamicStringSchema,
    action: ActionSchema,
    weight: z.number().optional(),
  }),
};

const TravelerStepperApi = {
  name: "TravelerStepper",
  schema: z.object({
    label: DynamicStringSchema,
    value: DynamicNumberSchema,
    min: z.number(),
    max: z.number(),
    helperText: DynamicStringSchema,
    weight: z.number().optional(),
  }),
};

export const WelcomePromptCard = createReactComponent(WelcomePromptCardApi, ({ props }: any) => {
  return (
    <article className="welcome-prompt-card">
      <h2>{props.title}</h2>
      <p className="welcome-prompt-message">{props.message}</p>
      <div className="welcome-prompt-examples">
        <p>{props.exampleOne}</p>
        <p>{props.exampleTwo}</p>
      </div>
    </article>
  );
});

export const TravelerStepper = createReactComponent(TravelerStepperApi, ({ props }: any) => {
  const value = Number.isFinite(props.value) ? Number(props.value) : props.min;
  const helperText = String(props.helperText || "").trim();
  const nextValue = (delta: number) => {
    const bounded = Math.max(props.min, Math.min(props.max, value + delta));
    props.setValue(bounded);
  };

  return (
    <div className="traveler-stepper">
      <div>
        <p className="traveler-stepper-label">{props.label}</p>
        {helperText ? <p className="traveler-stepper-helper">{helperText}</p> : null}
      </div>
      <div className="traveler-stepper-controls">
        <button
          type="button"
          aria-label="Remove traveler"
          disabled={value <= props.min}
          onClick={() => nextValue(-1)}
        >
          -
        </button>
        <strong>{value}</strong>
        <button
          type="button"
          aria-label="Add traveler"
          disabled={value >= props.max}
          onClick={() => nextValue(1)}
        >
          +
        </button>
      </div>
    </div>
  );
});

export const FlightOfferCard = createReactComponent(FlightOfferCardApi, ({ props }: any) => {
  return (
    <article className="flight-offer-card">
      <div className="flight-offer-topline">
        <div>
          <p className="flight-offer-airline">
            {props.airline} {props.flightNumber}
          </p>
          <p className="flight-offer-route">{props.route}</p>
        </div>
        <div className="flight-offer-price-block">
          <p className="flight-offer-price">{props.price}</p>
          <p className="flight-offer-cabin">{props.cabin}</p>
        </div>
      </div>

      <div className="flight-offer-grid">
        <div>
          <span>Timing</span>
          <p>
            {props.timing} • {props.duration}
          </p>
        </div>
        <div>
          <span>Routing</span>
          <p>{props.stops}</p>
        </div>
        <div>
          <span>Availability</span>
          <p>{props.meta}</p>
        </div>
        <div>
          <span>Fare</span>
          <p>{props.subtotal}</p>
        </div>
        <div>
          <span>Fare Brand</span>
          <p>{props.fareBrand}</p>
        </div>
        <div>
          <span>Fare Basis</span>
          <p>{props.fareBasis}</p>
        </div>
        <div>
          <span>Aircraft</span>
          <p>{props.aircraft}</p>
        </div>
        <div>
          <span>Baggage</span>
          <p>{props.baggage}</p>
        </div>
        <div className="flight-offer-grid-wide">
          <span>Policy</span>
          <p>{props.policy}</p>
        </div>
        <div className="flight-offer-grid-wide">
          <span>Emissions & Loyalty</span>
          <p>{props.emissions}</p>
        </div>
      </div>

      <div className="flight-offer-actions">
        <button type="button" onClick={props.action}>
          {props.buttonLabel}
        </button>
      </div>
    </article>
  );
});

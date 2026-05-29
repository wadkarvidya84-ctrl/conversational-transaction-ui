import { memo } from "react";
import type { CSSProperties } from "react";
import {
  AudioPlayer as DefaultAudioPlayer,
  Button as DefaultButton,
  Card as DefaultCard,
  CheckBox as DefaultCheckBox,
  Column as DefaultColumn,
  ComponentNode,
  DateTimeInput as DefaultDateTimeInput,
  Divider as DefaultDivider,
  Icon as DefaultIcon,
  Image as DefaultImage,
  List as DefaultList,
  Modal as DefaultModal,
  MultipleChoice as DefaultMultipleChoice,
  Row as DefaultRow,
  Slider as DefaultSlider,
  Tabs as DefaultTabs,
  Text as DefaultText,
  TextField as DefaultTextField,
  Video as DefaultVideo,
  classMapToString,
  stylesToObject,
  useA2UIComponent,
  type A2UIComponentProps,
  type Types,
} from "@a2ui/react";

function nodeHostStyle(weight: number | undefined): CSSProperties {
  return weight !== undefined ? ({ "--weight": weight } as CSSProperties) : {};
}

function renderChildren(children: unknown[], surfaceId: string) {
  return children.map((child, index) => {
    const childId =
      typeof child === "object" && child !== null && "id" in child
        ? (child as Types.AnyComponentNode).id
        : `child-${index}`;
    const childNode =
      typeof child === "object" && child !== null && "type" in child
        ? (child as Types.AnyComponentNode)
        : null;
    return <ComponentNode key={childId} node={childNode} surfaceId={surfaceId} />;
  });
}

export const TextAtom = memo(function TextAtom(props: A2UIComponentProps<Types.TextNode>) {
  return (
    <div className="flight-atom flight-atom-text">
      <DefaultText {...props} />
    </div>
  );
});

export const IconAtom = memo(function IconAtom(props: A2UIComponentProps<Types.IconNode>) {
  return (
    <div className="flight-atom flight-atom-icon">
      <DefaultIcon {...props} />
    </div>
  );
});

export const DividerAtom = memo(function DividerAtom(props: A2UIComponentProps<Types.DividerNode>) {
  return (
    <div className="flight-atom flight-atom-divider">
      <DefaultDivider {...props} />
    </div>
  );
});

export const RowAtom = memo(function RowAtom({ node, surfaceId }: A2UIComponentProps<Types.RowNode>) {
  const { theme } = useA2UIComponent(node, surfaceId);
  const props = node.properties;
  const alignment = props.alignment ?? "stretch";
  const distribution = props.distribution ?? "start";
  const children = Array.isArray(props.children) ? props.children : [];

  return (
    <div
      className="a2ui-row flight-atom flight-atom-row"
      data-alignment={alignment}
      data-distribution={distribution}
      style={nodeHostStyle(node.weight)}
    >
      <section
        className={classMapToString(theme.components.Row)}
        style={stylesToObject(theme.additionalStyles?.Row)}
      >
        {renderChildren(children, surfaceId)}
      </section>
    </div>
  );
});

export const ColumnAtom = memo(function ColumnAtom({
  node,
  surfaceId,
}: A2UIComponentProps<Types.ColumnNode>) {
  const { theme } = useA2UIComponent(node, surfaceId);
  const props = node.properties;
  const alignment = props.alignment ?? "stretch";
  const distribution = props.distribution ?? "start";
  const children = Array.isArray(props.children) ? props.children : [];

  return (
    <div
      className="a2ui-column flight-atom flight-atom-column"
      data-alignment={alignment}
      data-distribution={distribution}
      style={nodeHostStyle(node.weight)}
    >
      <section
        className={classMapToString(theme.components.Column)}
        style={stylesToObject(theme.additionalStyles?.Column)}
      >
        {renderChildren(children, surfaceId)}
      </section>
    </div>
  );
});

export const ListAtom = memo(function ListAtom({ node, surfaceId }: A2UIComponentProps<Types.ListNode>) {
  const { theme } = useA2UIComponent(node, surfaceId);
  const props = node.properties;
  const direction = props.direction ?? "vertical";
  const children = Array.isArray(props.children) ? props.children : [];

  return (
    <div
      className="a2ui-list flight-atom flight-atom-list"
      data-direction={direction}
      style={nodeHostStyle(node.weight)}
    >
      <section
        className={classMapToString(theme.components.List)}
        style={stylesToObject(theme.additionalStyles?.List)}
      >
        {renderChildren(children, surfaceId)}
      </section>
    </div>
  );
});

export const CardAtom = memo(function CardAtom({ node, surfaceId }: A2UIComponentProps<Types.CardNode>) {
  const { theme } = useA2UIComponent(node, surfaceId);
  const props = node.properties;
  const rawChildren = props.children ?? (props.child ? [props.child] : []);
  const children = Array.isArray(rawChildren) ? rawChildren : [];

  return (
    <div className="a2ui-card flight-atom flight-atom-card" style={nodeHostStyle(node.weight)}>
      <section
        className={classMapToString(theme.components.Card)}
        style={stylesToObject(theme.additionalStyles?.Card)}
      >
        {renderChildren(children, surfaceId)}
      </section>
    </div>
  );
});

export const ButtonAtom = memo(function ButtonAtom({
  node,
  surfaceId,
}: A2UIComponentProps<Types.ButtonNode>) {
  const { theme, sendAction } = useA2UIComponent(node, surfaceId);
  const props = node.properties;

  return (
    <div className="a2ui-button flight-atom flight-atom-button" style={nodeHostStyle(node.weight)}>
      <button
        className={classMapToString(theme.components.Button)}
        style={stylesToObject(theme.additionalStyles?.Button)}
        onClick={() => {
          if (props.action) {
            sendAction(props.action);
          }
        }}
      >
        <ComponentNode node={props.child} surfaceId={surfaceId} />
      </button>
    </div>
  );
});

export const SliderAtom = memo(function SliderAtom(props: A2UIComponentProps<Types.SliderNode>) {
  return (
    <div className="flight-atom flight-atom-slider">
      <DefaultSlider {...props} />
    </div>
  );
});

export const DateTimeInputAtom = memo(function DateTimeInputAtom(
  props: A2UIComponentProps<Types.DateTimeInputNode>,
) {
  return (
    <div className="flight-atom flight-atom-date-time-input">
      <DefaultDateTimeInput {...props} />
    </div>
  );
});

export const TextFieldAtom = memo(function TextFieldAtom(props: A2UIComponentProps<Types.TextFieldNode>) {
  return (
    <div className="flight-atom flight-atom-text-field">
      <DefaultTextField {...props} />
    </div>
  );
});

export const CheckBoxAtom = memo(function CheckBoxAtom(props: A2UIComponentProps<Types.CheckboxNode>) {
  return (
    <div className="flight-atom flight-atom-checkbox">
      <DefaultCheckBox {...props} />
    </div>
  );
});

export const TabsAtom = memo(function TabsAtom(props: A2UIComponentProps<Types.TabsNode>) {
  return (
    <div className="flight-atom flight-atom-tabs">
      <DefaultTabs {...props} />
    </div>
  );
});

export const ModalAtom = memo(function ModalAtom(props: A2UIComponentProps<Types.ModalNode>) {
  return (
    <div className="flight-atom flight-atom-modal">
      <DefaultModal {...props} />
    </div>
  );
});

export const MultipleChoiceAtom = memo(function MultipleChoiceAtom(
  props: A2UIComponentProps<Types.MultipleChoiceNode>,
) {
  return (
    <div className="flight-atom flight-atom-multiple-choice">
      <DefaultMultipleChoice {...props} />
    </div>
  );
});

export const ImageAtom = memo(function ImageAtom(props: A2UIComponentProps<Types.ImageNode>) {
  return (
    <div className="flight-atom flight-atom-image">
      <DefaultImage {...props} />
    </div>
  );
});

export const VideoAtom = memo(function VideoAtom(props: A2UIComponentProps<Types.VideoNode>) {
  return (
    <div className="flight-atom flight-atom-video">
      <DefaultVideo {...props} />
    </div>
  );
});

export const AudioPlayerAtom = memo(function AudioPlayerAtom(
  props: A2UIComponentProps<Types.AudioPlayerNode>,
) {
  return (
    <div className="flight-atom flight-atom-audio-player">
      <DefaultAudioPlayer {...props} />
    </div>
  );
});

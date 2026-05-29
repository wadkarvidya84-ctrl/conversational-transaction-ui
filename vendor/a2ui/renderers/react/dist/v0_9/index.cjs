'use strict';

var chunkQ7SFCCGT_cjs = require('../chunk-Q7SFCCGT.cjs');
var React3 = require('react');
var v0_9 = require('@a2ui/web_core/v0_9');
var jsxRuntime = require('react/jsx-runtime');
var basic_catalog = require('@a2ui/web_core/v0_9/basic_catalog');
var zod = require('zod');

function _interopDefault (e) { return e && e.__esModule ? e : { default: e }; }

var React3__default = /*#__PURE__*/_interopDefault(React3);

var ResolvedChild = React3.memo(
  ({
    surface,
    id,
    basePath,
    compImpl,
    componentModel
  }) => {
    const ComponentToRender = compImpl.render;
    const context = React3.useMemo(
      () => new v0_9.ComponentContext(surface, id, basePath),
      // componentModel is used as a trigger for recreation even if not in the body
      // eslint-disable-next-line react-hooks/exhaustive-deps
      [surface, id, basePath, componentModel]
    );
    const buildChild = React3.useCallback(
      (childId, specificPath) => {
        const path = specificPath || context.dataContext.path;
        return /* @__PURE__ */ jsxRuntime.jsx(
          DeferredChild,
          {
            surface,
            id: childId,
            basePath: path
          },
          `${childId}-${path}`
        );
      },
      [surface, context.dataContext.path]
    );
    return /* @__PURE__ */ jsxRuntime.jsx(ComponentToRender, { context, buildChild });
  }
);
ResolvedChild.displayName = "ResolvedChild";
var DeferredChild = React3.memo(({ surface, id, basePath }) => {
  const store = React3.useMemo(() => {
    let version = 0;
    return {
      subscribe: (cb) => {
        const unsub1 = surface.componentsModel.onCreated.subscribe((comp) => {
          if (comp.id === id) {
            version++;
            cb();
          }
        });
        const unsub2 = surface.componentsModel.onDeleted.subscribe((delId) => {
          if (delId === id) {
            version++;
            cb();
          }
        });
        return () => {
          unsub1.unsubscribe();
          unsub2.unsubscribe();
        };
      },
      getSnapshot: () => {
        const comp = surface.componentsModel.get(id);
        return comp ? `${comp.type}-${version}` : `missing-${version}`;
      }
    };
  }, [surface, id]);
  React3.useSyncExternalStore(store.subscribe, store.getSnapshot);
  const componentModel = surface.componentsModel.get(id);
  if (!componentModel) {
    return /* @__PURE__ */ jsxRuntime.jsxs("div", { style: { color: "gray", padding: "4px" }, children: [
      "[Loading ",
      id,
      "...]"
    ] });
  }
  const compImpl = surface.catalog.components.get(componentModel.type);
  if (!compImpl) {
    return /* @__PURE__ */ jsxRuntime.jsxs("div", { style: { color: "red" }, children: [
      "Unknown component: ",
      componentModel.type
    ] });
  }
  return /* @__PURE__ */ jsxRuntime.jsx(
    ResolvedChild,
    {
      surface,
      id,
      basePath,
      componentModel,
      compImpl
    }
  );
});
DeferredChild.displayName = "DeferredChild";
var A2uiSurface = ({
  surface
}) => {
  return /* @__PURE__ */ jsxRuntime.jsx(DeferredChild, { surface, id: "root", basePath: "/" });
};
function createReactComponent(api, RenderComponent) {
  const MemoizedRender = React3.memo(RenderComponent, (prev, next) => {
    if (prev.props !== next.props) return false;
    if (prev.context.componentModel.id !== next.context.componentModel.id) return false;
    if (prev.context.dataContext.path !== next.context.dataContext.path) return false;
    return true;
  });
  const ReactWrapper = ({ context, buildChild }) => {
    const bindingRef = React3.useRef(null);
    if (!bindingRef.current) {
      bindingRef.current = new v0_9.GenericBinder(context, api.schema);
    } else if (bindingRef.current.context !== context) {
      bindingRef.current.dispose();
      bindingRef.current = new v0_9.GenericBinder(context, api.schema);
    }
    const binding = bindingRef.current;
    const subscribe = React3.useCallback(
      (callback) => {
        const sub = binding.subscribe(callback);
        return () => sub.unsubscribe();
      },
      [binding]
    );
    const getSnapshot = React3.useCallback(() => binding.snapshot, [binding]);
    const props = React3.useSyncExternalStore(subscribe, getSnapshot);
    React3.useEffect(() => {
      return () => binding.dispose();
    }, [binding]);
    return /* @__PURE__ */ jsxRuntime.jsx(MemoizedRender, { props: props || {}, buildChild, context });
  };
  return {
    name: api.name,
    schema: api.schema,
    render: ReactWrapper
  };
}
function createBinderlessComponent(api, RenderComponent) {
  return {
    name: api.name,
    schema: api.schema,
    render: RenderComponent
  };
}

// src/v0_9/catalog/basic/utils.ts
var LEAF_MARGIN = "8px";
var CONTAINER_PADDING = "16px";
var STANDARD_BORDER = "1px solid #ccc";
var STANDARD_RADIUS = "8px";
var mapJustify = (j) => {
  switch (j) {
    case "center":
      return "center";
    case "end":
      return "flex-end";
    case "spaceAround":
      return "space-around";
    case "spaceBetween":
      return "space-between";
    case "spaceEvenly":
      return "space-evenly";
    case "start":
      return "flex-start";
    case "stretch":
      return "stretch";
    default:
      return "flex-start";
  }
};
var mapAlign = (a) => {
  switch (a) {
    case "start":
      return "flex-start";
    case "center":
      return "center";
    case "end":
      return "flex-end";
    case "stretch":
      return "stretch";
    default:
      return "stretch";
  }
};
var getBaseLeafStyle = () => ({
  margin: LEAF_MARGIN,
  boxSizing: "border-box"
});
var getBaseContainerStyle = () => ({
  margin: LEAF_MARGIN,
  padding: CONTAINER_PADDING,
  border: STANDARD_BORDER,
  borderRadius: STANDARD_RADIUS,
  boxSizing: "border-box"
});
var Text = createReactComponent(basic_catalog.TextApi, ({ props }) => {
  const text = props.text ?? "";
  const style = {
    ...getBaseLeafStyle(),
    display: "inline-block"
  };
  switch (props.variant) {
    case "h1":
      return /* @__PURE__ */ jsxRuntime.jsx("h1", { style, children: text });
    case "h2":
      return /* @__PURE__ */ jsxRuntime.jsx("h2", { style, children: text });
    case "h3":
      return /* @__PURE__ */ jsxRuntime.jsx("h3", { style, children: text });
    case "h4":
      return /* @__PURE__ */ jsxRuntime.jsx("h4", { style, children: text });
    case "h5":
      return /* @__PURE__ */ jsxRuntime.jsx("h5", { style, children: text });
    case "caption":
      return /* @__PURE__ */ jsxRuntime.jsx("caption", { style: { ...style, color: "#666", textAlign: "left" }, children: text });
    case "body":
    default:
      return /* @__PURE__ */ jsxRuntime.jsx("span", { style, children: text });
  }
});
var Image = createReactComponent(basic_catalog.ImageApi, ({ props }) => {
  const mapFit = (fit) => {
    if (fit === "scaleDown") return "scale-down";
    return fit || "fill";
  };
  const style = {
    ...getBaseLeafStyle(),
    objectFit: mapFit(props.fit),
    width: "100%",
    height: "auto",
    display: "block"
  };
  if (props.variant === "icon") {
    style.width = "24px";
    style.height = "24px";
  } else if (props.variant === "avatar") {
    style.width = "40px";
    style.height = "40px";
    style.borderRadius = "50%";
  } else if (props.variant === "smallFeature") {
    style.maxWidth = "100px";
  } else if (props.variant === "largeFeature") {
    style.maxHeight = "400px";
  } else if (props.variant === "header") {
    style.height = "200px";
    style.objectFit = "cover";
  }
  return /* @__PURE__ */ jsxRuntime.jsx("img", { src: props.url, alt: props.description || "", style });
});
var Icon = createReactComponent(basic_catalog.IconApi, ({ props }) => {
  const iconName = typeof props.name === "string" ? props.name : props.name?.path;
  const style = {
    ...getBaseLeafStyle(),
    fontSize: "24px",
    width: "24px",
    height: "24px",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center"
  };
  return /* @__PURE__ */ jsxRuntime.jsx("span", { className: "material-symbols-outlined", style, children: iconName });
});
var Video = createReactComponent(basic_catalog.VideoApi, ({ props }) => {
  const style = {
    ...getBaseLeafStyle(),
    width: "100%",
    aspectRatio: "16/9"
  };
  return /* @__PURE__ */ jsxRuntime.jsx("video", { src: props.url, controls: true, style });
});
var AudioPlayer = createReactComponent(basic_catalog.AudioPlayerApi, ({ props }) => {
  const style = {
    ...getBaseLeafStyle(),
    width: "100%"
  };
  return /* @__PURE__ */ jsxRuntime.jsxs("div", { style: { display: "flex", flexDirection: "column", gap: "4px", width: "100%" }, children: [
    props.description && /* @__PURE__ */ jsxRuntime.jsx("span", { style: { fontSize: "12px", color: "#666" }, children: props.description }),
    /* @__PURE__ */ jsxRuntime.jsx("audio", { src: props.url, controls: true, style })
  ] });
});
var ChildList = ({ childList, buildChild }) => {
  if (Array.isArray(childList)) {
    return /* @__PURE__ */ jsxRuntime.jsx(jsxRuntime.Fragment, { children: childList.map((item, i) => {
      if (item && typeof item === "object" && "id" in item) {
        const node = item;
        return /* @__PURE__ */ jsxRuntime.jsx(React3__default.default.Fragment, { children: buildChild(node.id, node.basePath) }, `${node.id}-${i}`);
      }
      if (typeof item === "string") {
        return /* @__PURE__ */ jsxRuntime.jsx(React3__default.default.Fragment, { children: buildChild(item) }, `${item}-${i}`);
      }
      return null;
    }) });
  }
  return null;
};
var Row = createReactComponent(basic_catalog.RowApi, ({ props, buildChild, context }) => {
  return /* @__PURE__ */ jsxRuntime.jsx(
    "div",
    {
      style: {
        display: "flex",
        flexDirection: "row",
        justifyContent: mapJustify(props.justify),
        alignItems: mapAlign(props.align),
        width: "100%",
        margin: 0,
        padding: 0
      },
      children: /* @__PURE__ */ jsxRuntime.jsx(ChildList, { childList: props.children, buildChild, context })
    }
  );
});
var Column = createReactComponent(basic_catalog.ColumnApi, ({ props, buildChild, context }) => {
  return /* @__PURE__ */ jsxRuntime.jsx(
    "div",
    {
      style: {
        display: "flex",
        flexDirection: "column",
        justifyContent: mapJustify(props.justify),
        alignItems: mapAlign(props.align),
        width: "100%",
        margin: 0,
        padding: 0
      },
      children: /* @__PURE__ */ jsxRuntime.jsx(ChildList, { childList: props.children, buildChild, context })
    }
  );
});
var List = createReactComponent(basic_catalog.ListApi, ({ props, buildChild, context }) => {
  const isHorizontal = props.direction === "horizontal";
  const style = {
    display: "flex",
    flexDirection: isHorizontal ? "row" : "column",
    alignItems: mapAlign(props.align),
    overflowX: isHorizontal ? "auto" : "hidden",
    overflowY: isHorizontal ? "hidden" : "auto",
    width: "100%",
    margin: 0,
    padding: 0
  };
  return /* @__PURE__ */ jsxRuntime.jsx("div", { style, children: /* @__PURE__ */ jsxRuntime.jsx(ChildList, { childList: props.children, buildChild, context }) });
});
var Card = createReactComponent(basic_catalog.CardApi, ({ props, buildChild }) => {
  const style = {
    ...getBaseContainerStyle(),
    backgroundColor: "#fff",
    boxShadow: "0 2px 4px rgba(0,0,0,0.1)",
    width: "100%"
  };
  return /* @__PURE__ */ jsxRuntime.jsx("div", { style, children: props.child ? buildChild(props.child) : null });
});
var Tabs = createReactComponent(basic_catalog.TabsApi, ({ props, buildChild }) => {
  const [selectedIndex, setSelectedIndex] = React3.useState(0);
  const tabs = props.tabs || [];
  const activeTab = tabs[selectedIndex];
  return /* @__PURE__ */ jsxRuntime.jsxs("div", { style: { display: "flex", flexDirection: "column", width: "100%", margin: LEAF_MARGIN }, children: [
    /* @__PURE__ */ jsxRuntime.jsx("div", { style: { display: "flex", borderBottom: "1px solid #ccc", marginBottom: "8px" }, children: tabs.map((tab, i) => /* @__PURE__ */ jsxRuntime.jsx(
      "button",
      {
        onClick: () => setSelectedIndex(i),
        style: {
          padding: "8px 16px",
          border: "none",
          background: "none",
          borderBottom: selectedIndex === i ? "2px solid var(--a2ui-primary-color, #007bff)" : "none",
          fontWeight: selectedIndex === i ? "bold" : "normal",
          cursor: "pointer",
          color: selectedIndex === i ? "var(--a2ui-primary-color, #007bff)" : "inherit"
        },
        children: tab.title
      },
      i
    )) }),
    /* @__PURE__ */ jsxRuntime.jsx("div", { style: { flex: 1 }, children: activeTab ? buildChild(activeTab.child) : null })
  ] });
});
var Divider = createReactComponent(basic_catalog.DividerApi, ({ props }) => {
  const isVertical = props.axis === "vertical";
  const style = {
    margin: LEAF_MARGIN,
    border: "none",
    backgroundColor: "#ccc"
  };
  if (isVertical) {
    style.width = "1px";
    style.height = "100%";
  } else {
    style.width = "100%";
    style.height = "1px";
  }
  return /* @__PURE__ */ jsxRuntime.jsx("div", { style });
});
var Modal = createReactComponent(basic_catalog.ModalApi, ({ props, buildChild }) => {
  const [isOpen, setIsOpen] = React3.useState(false);
  return /* @__PURE__ */ jsxRuntime.jsxs(jsxRuntime.Fragment, { children: [
    /* @__PURE__ */ jsxRuntime.jsx("div", { onClick: () => setIsOpen(true), style: { display: "inline-block" }, children: props.trigger ? buildChild(props.trigger) : null }),
    isOpen && /* @__PURE__ */ jsxRuntime.jsx(
      "div",
      {
        style: {
          position: "fixed",
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          backgroundColor: "rgba(0,0,0,0.5)",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          zIndex: 1e3
        },
        onClick: () => setIsOpen(false),
        children: /* @__PURE__ */ jsxRuntime.jsxs(
          "div",
          {
            style: {
              backgroundColor: "#fff",
              padding: "24px",
              borderRadius: "8px",
              maxWidth: "90%",
              maxHeight: "90%",
              overflow: "auto",
              display: "flex",
              flexDirection: "column"
            },
            onClick: (e) => e.stopPropagation(),
            children: [
              /* @__PURE__ */ jsxRuntime.jsx("div", { style: { display: "flex", justifyContent: "flex-end" }, children: /* @__PURE__ */ jsxRuntime.jsx(
                "button",
                {
                  onClick: () => setIsOpen(false),
                  style: {
                    border: "none",
                    background: "none",
                    fontSize: "20px",
                    cursor: "pointer",
                    padding: "4px"
                  },
                  children: "\xD7"
                }
              ) }),
              /* @__PURE__ */ jsxRuntime.jsx("div", { style: { flex: 1 }, children: props.content ? buildChild(props.content) : null })
            ]
          }
        )
      }
    )
  ] });
});
var Button = createReactComponent(basic_catalog.ButtonApi, ({ props, buildChild }) => {
  const style = {
    margin: LEAF_MARGIN,
    padding: "8px 16px",
    cursor: "pointer",
    border: props.variant === "borderless" ? "none" : "1px solid #ccc",
    backgroundColor: props.variant === "primary" ? "var(--a2ui-primary-color, #007bff)" : props.variant === "borderless" ? "transparent" : "#fff",
    color: props.variant === "primary" ? "#fff" : "inherit",
    borderRadius: "4px",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    boxSizing: "border-box"
  };
  return /* @__PURE__ */ jsxRuntime.jsx("button", { style, onClick: props.action, disabled: props.isValid === false, children: props.child ? buildChild(props.child) : null });
});
var TextField = createReactComponent(basic_catalog.TextFieldApi, ({ props }) => {
  const onChange = (e) => {
    props.setValue(e.target.value);
  };
  const isLong = props.variant === "longText";
  const type = props.variant === "number" ? "number" : props.variant === "obscured" ? "password" : "text";
  const style = {
    padding: "8px",
    width: "100%",
    border: STANDARD_BORDER,
    borderRadius: STANDARD_RADIUS,
    boxSizing: "border-box"
  };
  const uniqueId = React3__default.default.useId();
  const hasError = props.validationErrors && props.validationErrors.length > 0;
  return /* @__PURE__ */ jsxRuntime.jsxs(
    "div",
    {
      style: {
        display: "flex",
        flexDirection: "column",
        gap: "4px",
        width: "100%",
        margin: LEAF_MARGIN
      },
      children: [
        props.label && /* @__PURE__ */ jsxRuntime.jsx("label", { htmlFor: uniqueId, style: { fontSize: "14px", fontWeight: "bold" }, children: props.label }),
        isLong ? /* @__PURE__ */ jsxRuntime.jsx(
          "textarea",
          {
            id: uniqueId,
            style: { ...style, borderColor: hasError ? "red" : STANDARD_BORDER },
            value: props.value || "",
            onChange
          }
        ) : /* @__PURE__ */ jsxRuntime.jsx(
          "input",
          {
            id: uniqueId,
            type,
            style: { ...style, borderColor: hasError ? "red" : STANDARD_BORDER },
            value: props.value || "",
            onChange
          }
        ),
        hasError && /* @__PURE__ */ jsxRuntime.jsx("span", { style: { fontSize: "12px", color: "red" }, children: props.validationErrors[0] })
      ]
    }
  );
});
var CheckBox = createReactComponent(basic_catalog.CheckBoxApi, ({ props }) => {
  const onChange = (e) => {
    props.setValue(e.target.checked);
  };
  const uniqueId = React3__default.default.useId();
  const hasError = props.validationErrors && props.validationErrors.length > 0;
  return /* @__PURE__ */ jsxRuntime.jsxs("div", { style: { display: "flex", flexDirection: "column", margin: LEAF_MARGIN }, children: [
    /* @__PURE__ */ jsxRuntime.jsxs("div", { style: { display: "flex", alignItems: "center", gap: "8px" }, children: [
      /* @__PURE__ */ jsxRuntime.jsx(
        "input",
        {
          id: uniqueId,
          type: "checkbox",
          checked: !!props.value,
          onChange,
          style: { cursor: "pointer", outline: hasError ? "1px solid red" : "none" }
        }
      ),
      props.label && /* @__PURE__ */ jsxRuntime.jsx(
        "label",
        {
          htmlFor: uniqueId,
          style: { cursor: "pointer", color: hasError ? "red" : "inherit" },
          children: props.label
        }
      )
    ] }),
    hasError && /* @__PURE__ */ jsxRuntime.jsx("span", { style: { fontSize: "12px", color: "red", marginTop: "4px" }, children: props.validationErrors?.[0] })
  ] });
});
var ChoicePicker = createReactComponent(basic_catalog.ChoicePickerApi, ({ props, context }) => {
  const [filter, setFilter] = React3.useState("");
  const values = Array.isArray(props.value) ? props.value : [];
  const isMutuallyExclusive = props.variant === "mutuallyExclusive";
  const onToggle = (val) => {
    if (isMutuallyExclusive) {
      props.setValue([val]);
    } else {
      const newValues = values.includes(val) ? values.filter((v) => v !== val) : [...values, val];
      props.setValue(newValues);
    }
  };
  const options = (props.options || []).filter(
    (opt) => !props.filterable || filter === "" || String(opt.label).toLowerCase().includes(filter.toLowerCase())
  );
  const containerStyle = {
    display: "flex",
    flexDirection: "column",
    gap: "8px",
    margin: LEAF_MARGIN,
    width: "100%"
  };
  const listStyle = {
    display: "flex",
    flexDirection: props.displayStyle === "chips" ? "row" : "column",
    flexWrap: props.displayStyle === "chips" ? "wrap" : "nowrap",
    gap: "8px"
  };
  return /* @__PURE__ */ jsxRuntime.jsxs("div", { style: containerStyle, children: [
    props.label && /* @__PURE__ */ jsxRuntime.jsx("strong", { style: { fontSize: "14px" }, children: props.label }),
    props.filterable && /* @__PURE__ */ jsxRuntime.jsx(
      "input",
      {
        type: "text",
        placeholder: "Filter options...",
        value: filter,
        onChange: (e) => setFilter(e.target.value),
        style: { padding: "4px 8px", border: STANDARD_BORDER, borderRadius: STANDARD_RADIUS }
      }
    ),
    /* @__PURE__ */ jsxRuntime.jsx("div", { style: listStyle, children: options.map((opt, i) => {
      const isSelected = values.includes(opt.value);
      if (props.displayStyle === "chips") {
        return /* @__PURE__ */ jsxRuntime.jsx(
          "button",
          {
            onClick: () => onToggle(opt.value),
            style: {
              padding: "4px 12px",
              borderRadius: "16px",
              border: isSelected ? "1px solid var(--a2ui-primary-color, #007bff)" : STANDARD_BORDER,
              backgroundColor: isSelected ? "var(--a2ui-primary-color, #007bff)" : "#fff",
              color: isSelected ? "#fff" : "inherit",
              cursor: "pointer",
              fontSize: "12px"
            },
            children: opt.label
          },
          i
        );
      }
      return /* @__PURE__ */ jsxRuntime.jsxs(
        "label",
        {
          style: { display: "flex", alignItems: "center", gap: "8px", cursor: "pointer" },
          children: [
            /* @__PURE__ */ jsxRuntime.jsx(
              "input",
              {
                type: isMutuallyExclusive ? "radio" : "checkbox",
                checked: isSelected,
                onChange: () => onToggle(opt.value),
                name: isMutuallyExclusive ? `choice-${context.componentModel.id}` : void 0
              }
            ),
            /* @__PURE__ */ jsxRuntime.jsx("span", { style: { fontSize: "14px" }, children: opt.label })
          ]
        },
        i
      );
    }) })
  ] });
});
var Slider = createReactComponent(basic_catalog.SliderApi, ({ props }) => {
  const onChange = (e) => {
    props.setValue(Number(e.target.value));
  };
  const uniqueId = React3__default.default.useId();
  return /* @__PURE__ */ jsxRuntime.jsxs(
    "div",
    {
      style: {
        display: "flex",
        flexDirection: "column",
        gap: "4px",
        margin: LEAF_MARGIN,
        width: "100%"
      },
      children: [
        /* @__PURE__ */ jsxRuntime.jsxs("div", { style: { display: "flex", justifyContent: "space-between" }, children: [
          props.label && /* @__PURE__ */ jsxRuntime.jsx("label", { htmlFor: uniqueId, style: { fontSize: "14px", fontWeight: "bold" }, children: props.label }),
          /* @__PURE__ */ jsxRuntime.jsx("span", { style: { fontSize: "12px", color: "#666" }, children: props.value })
        ] }),
        /* @__PURE__ */ jsxRuntime.jsx(
          "input",
          {
            id: uniqueId,
            type: "range",
            min: props.min ?? 0,
            max: props.max,
            value: props.value ?? 0,
            onChange,
            style: { width: "100%", cursor: "pointer" }
          }
        )
      ]
    }
  );
});
var DateTimeInput = createReactComponent(basic_catalog.DateTimeInputApi, ({ props }) => {
  const onChange = (e) => {
    props.setValue(e.target.value);
  };
  const uniqueId = React3__default.default.useId();
  let type = "datetime-local";
  if (props.enableDate && !props.enableTime) type = "date";
  if (!props.enableDate && props.enableTime) type = "time";
  const style = {
    padding: "8px",
    width: "100%",
    border: STANDARD_BORDER,
    borderRadius: STANDARD_RADIUS,
    boxSizing: "border-box"
  };
  return /* @__PURE__ */ jsxRuntime.jsxs(
    "div",
    {
      style: {
        display: "flex",
        flexDirection: "column",
        gap: "4px",
        width: "100%",
        margin: LEAF_MARGIN
      },
      children: [
        props.label && /* @__PURE__ */ jsxRuntime.jsx("label", { htmlFor: uniqueId, style: { fontSize: "14px", fontWeight: "bold" }, children: props.label }),
        /* @__PURE__ */ jsxRuntime.jsx(
          "input",
          {
            id: uniqueId,
            type,
            style,
            value: props.value || "",
            onChange,
            min: typeof props.min === "string" ? props.min : void 0,
            max: typeof props.max === "string" ? props.max : void 0
          }
        )
      ]
    }
  );
});

// src/v0_9/catalog/basic/index.ts
var basicComponents = [
  Text,
  Image,
  Icon,
  Video,
  AudioPlayer,
  Row,
  Column,
  List,
  Card,
  Tabs,
  Divider,
  Modal,
  Button,
  TextField,
  CheckBox,
  ChoicePicker,
  Slider,
  DateTimeInput
];
var basicCatalog = new v0_9.Catalog(
  "https://a2ui.org/specification/v0_9/basic_catalog.json",
  basicComponents,
  basic_catalog.BASIC_FUNCTIONS
);

// src/v0_9/catalog/minimal/index.ts
var minimal_exports = {};
chunkQ7SFCCGT_cjs.__export(minimal_exports, {
  Button: () => Button2,
  Column: () => Column2,
  Row: () => Row2,
  Text: () => Text2,
  TextField: () => TextField2,
  minimalCatalog: () => minimalCatalog
});
var TextSchema = zod.z.object({
  text: v0_9.CommonSchemas.DynamicString,
  variant: zod.z.enum(["h1", "h2", "h3", "h4", "h5", "caption", "body"]).optional()
});
var TextApiDef = {
  name: "Text",
  schema: TextSchema
};
var Text2 = createReactComponent(TextApiDef, ({ props }) => {
  const text = props.text ?? "";
  switch (props.variant) {
    case "h1":
      return /* @__PURE__ */ jsxRuntime.jsx("h1", { children: text });
    case "h2":
      return /* @__PURE__ */ jsxRuntime.jsx("h2", { children: text });
    case "h3":
      return /* @__PURE__ */ jsxRuntime.jsx("h3", { children: text });
    case "h4":
      return /* @__PURE__ */ jsxRuntime.jsx("h4", { children: text });
    case "h5":
      return /* @__PURE__ */ jsxRuntime.jsx("h5", { children: text });
    case "caption":
      return /* @__PURE__ */ jsxRuntime.jsx("small", { children: text });
    case "body":
    default:
      return /* @__PURE__ */ jsxRuntime.jsx("span", { children: text });
  }
});
var ButtonSchema = zod.z.object({
  child: v0_9.CommonSchemas.ComponentId,
  action: v0_9.CommonSchemas.Action,
  variant: zod.z.enum(["primary", "borderless"]).optional()
});
var ButtonApiDef = {
  name: "Button",
  schema: ButtonSchema
};
var Button2 = createReactComponent(ButtonApiDef, ({ props, buildChild }) => {
  const style = {
    padding: "8px 16px",
    cursor: "pointer",
    border: props.variant === "borderless" ? "none" : "1px solid #ccc",
    backgroundColor: props.variant === "primary" ? "#007bff" : "transparent",
    color: props.variant === "primary" ? "#fff" : "inherit",
    borderRadius: "4px"
  };
  return /* @__PURE__ */ jsxRuntime.jsx("button", { style, onClick: props.action, children: props.child ? buildChild(props.child) : null });
});
var ChildList2 = ({ childList, buildChild }) => {
  if (Array.isArray(childList)) {
    return /* @__PURE__ */ jsxRuntime.jsx(jsxRuntime.Fragment, { children: childList.map((item, i) => {
      if (item && typeof item === "object" && "id" in item) {
        const node = item;
        return /* @__PURE__ */ jsxRuntime.jsx(React3__default.default.Fragment, { children: buildChild(node.id, node.basePath) }, `${node.id}-${i}`);
      }
      if (typeof item === "string") {
        return /* @__PURE__ */ jsxRuntime.jsx(React3__default.default.Fragment, { children: buildChild(item) }, `${item}-${i}`);
      }
      return null;
    }) });
  }
  return null;
};
var RowSchema = zod.z.object({
  children: v0_9.CommonSchemas.ChildList,
  justify: zod.z.enum(["center", "end", "spaceAround", "spaceBetween", "spaceEvenly", "start", "stretch"]).optional(),
  align: zod.z.enum(["start", "center", "end", "stretch"]).optional()
});
var mapJustify2 = (j) => {
  switch (j) {
    case "center":
      return "center";
    case "end":
      return "flex-end";
    case "spaceAround":
      return "space-around";
    case "spaceBetween":
      return "space-between";
    case "spaceEvenly":
      return "space-evenly";
    case "start":
      return "flex-start";
    case "stretch":
      return "stretch";
    default:
      return "flex-start";
  }
};
var mapAlign2 = (a) => {
  switch (a) {
    case "start":
      return "flex-start";
    case "center":
      return "center";
    case "end":
      return "flex-end";
    case "stretch":
      return "stretch";
    default:
      return "stretch";
  }
};
var RowApiDef = {
  name: "Row",
  schema: RowSchema
};
var Row2 = createReactComponent(RowApiDef, ({ props, buildChild }) => {
  return /* @__PURE__ */ jsxRuntime.jsx(
    "div",
    {
      style: {
        display: "flex",
        flexDirection: "row",
        justifyContent: mapJustify2(props.justify),
        alignItems: mapAlign2(props.align)
      },
      children: /* @__PURE__ */ jsxRuntime.jsx(ChildList2, { childList: props.children, buildChild })
    }
  );
});
var ColumnSchema = zod.z.object({
  children: v0_9.CommonSchemas.ChildList,
  justify: zod.z.enum(["start", "center", "end", "spaceBetween", "spaceAround", "spaceEvenly", "stretch"]).optional(),
  align: zod.z.enum(["center", "end", "start", "stretch"]).optional()
});
var mapJustify3 = (j) => {
  switch (j) {
    case "center":
      return "center";
    case "end":
      return "flex-end";
    case "spaceAround":
      return "space-around";
    case "spaceBetween":
      return "space-between";
    case "spaceEvenly":
      return "space-evenly";
    case "start":
      return "flex-start";
    case "stretch":
      return "stretch";
    default:
      return "flex-start";
  }
};
var mapAlign3 = (a) => {
  switch (a) {
    case "start":
      return "flex-start";
    case "center":
      return "center";
    case "end":
      return "flex-end";
    case "stretch":
      return "stretch";
    default:
      return "stretch";
  }
};
var ColumnApiDef = {
  name: "Column",
  schema: ColumnSchema
};
var Column2 = createReactComponent(ColumnApiDef, ({ props, buildChild }) => {
  return /* @__PURE__ */ jsxRuntime.jsx(
    "div",
    {
      style: {
        display: "flex",
        flexDirection: "column",
        justifyContent: mapJustify3(props.justify),
        alignItems: mapAlign3(props.align),
        gap: "8px"
      },
      children: /* @__PURE__ */ jsxRuntime.jsx(ChildList2, { childList: props.children, buildChild })
    }
  );
});
var TextFieldSchema = zod.z.object({
  label: v0_9.CommonSchemas.DynamicString,
  value: v0_9.CommonSchemas.DynamicString,
  variant: zod.z.enum(["longText", "number", "shortText", "obscured"]).optional(),
  validationRegexp: zod.z.string().optional()
});
var TextFieldApiDef = {
  name: "TextField",
  schema: TextFieldSchema
};
var TextField2 = createReactComponent(TextFieldApiDef, ({ props, context }) => {
  const onChange = (e) => {
    if (props.setValue) {
      props.setValue(e.target.value);
    }
  };
  const isLong = props.variant === "longText";
  const type = props.variant === "number" ? "number" : props.variant === "obscured" ? "password" : "text";
  const style = {
    padding: "8px",
    width: "100%",
    border: "1px solid #ccc",
    borderRadius: "4px",
    boxSizing: "border-box"
  };
  const id = `textfield-${context.componentModel.id}`;
  return /* @__PURE__ */ jsxRuntime.jsxs("div", { style: { display: "flex", flexDirection: "column", gap: "4px", width: "100%" }, children: [
    props.label && /* @__PURE__ */ jsxRuntime.jsx("label", { htmlFor: id, style: { fontSize: "14px", fontWeight: "bold" }, children: props.label }),
    isLong ? /* @__PURE__ */ jsxRuntime.jsx("textarea", { id, style, value: props.value || "", onChange }) : /* @__PURE__ */ jsxRuntime.jsx("input", { id, type, style, value: props.value || "", onChange })
  ] });
});
var minimalComponents = [Text2, Button2, Row2, Column2, TextField2];
var minimalCatalog = new v0_9.Catalog(
  "https://a2ui.org/specification/v0_9/catalogs/minimal/minimal_catalog.json",
  minimalComponents,
  [
    v0_9.createFunctionImplementation(
      {
        name: "capitalize",
        returnType: "string",
        schema: zod.z.object({
          value: zod.z.unknown()
        })
      },
      (args) => {
        const val = args.value;
        if (typeof val === "string") {
          return val.toUpperCase();
        }
        return val;
      }
    )
  ]
);

exports.A2uiSurface = A2uiSurface;
exports.AudioPlayer = AudioPlayer;
exports.Button = Button;
exports.Card = Card;
exports.CheckBox = CheckBox;
exports.ChoicePicker = ChoicePicker;
exports.Column = Column;
exports.DateTimeInput = DateTimeInput;
exports.DeferredChild = DeferredChild;
exports.Divider = Divider;
exports.Icon = Icon;
exports.Image = Image;
exports.List = List;
exports.MinimalCatalog = minimal_exports;
exports.Modal = Modal;
exports.Row = Row;
exports.Slider = Slider;
exports.Tabs = Tabs;
exports.Text = Text;
exports.TextField = TextField;
exports.Video = Video;
exports.basicCatalog = basicCatalog;
exports.createBinderlessComponent = createBinderlessComponent;
exports.createReactComponent = createReactComponent;
exports.minimalCatalog = minimalCatalog;
//# sourceMappingURL=index.cjs.map
//# sourceMappingURL=index.cjs.map
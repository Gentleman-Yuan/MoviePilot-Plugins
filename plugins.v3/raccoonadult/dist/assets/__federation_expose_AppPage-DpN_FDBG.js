import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { g as genericComponent, p as propsFactory, o as omit, m as makeVOverlayProps, V as VDialogTransition, u as useProxiedModel, a as useScopeId, b as useRender, c as VOverlay, d as VDefaultsProvider, f as forwardRefs, e as getActiveElement, k as keys, h as makeThemeProps, i as makeTagProps, j as makeComponentProps, l as provideTheme, n as useRtl, q as useLocale, r as useGroup, I as IN_BROWSER, s as getScrollParent, t as VBtn, P as PREFERS_REDUCED_MOTION, v as convertToUnit, w as makeLazyProps, x as makeGroupItemProps, y as useGroupItem, z as useSsrBoot, A as useLazy, M as MaybeTransition, B as makeVariantProps, C as makeSizeProps, D as makeRoundedProps, E as makeElevationProps, F as makeDensityProps, G as makeBorderProps, H as IconValue, J as useDisplay, K as provideDefaults, L as useResizeObserver, N as createRange, O as keyValues, Q as useDensity, R as makePositionProps, S as makeLocationProps, T as usePosition, U as useVariant, W as useRounded, X as useToggleScope, Y as refElement, Z as genOverlays, _ as VProgressLinear, $ as makeVBtnProps, a0 as useTextColor, a1 as useBackgroundColor, a2 as animate, a3 as standardEasing, a4 as makeVSlideGroupProps, a5 as pick, a6 as VSlideGroup, a7 as isObject, a8 as _export_sfc, a9 as VChip, aa as VTextField, ab as VAlert, ac as VProgressCircular, ad as VIcon, ae as VMenu, af as VList, ag as VListItem, ah as VDivider, ai as VSelect, aj as VSpacer, ak as VCard, al as VCardItem, am as VCardTitle, an as VCardSubtitle, ao as VAvatar, ap as VCardText, aq as VListItemTitle, ar as VListItemSubtitle, as as VCardActions } from './_plugin-vue_export-helper-f9jHzkqn.js';

const {computed: computed$8,inject: inject$3,onActivated,onBeforeUnmount: onBeforeUnmount$1,onDeactivated,onMounted: onMounted$2,provide: provide$1,reactive: reactive$1,ref: ref$6,shallowRef: shallowRef$4,toRef: toRef$3,useId} = await importShared('vue');
const VuetifyLayoutKey = Symbol.for('vuetify:layout');
function useLayout() {
  const layout = inject$3(VuetifyLayoutKey);
  if (!layout) throw new Error('[Vuetify] Could not find injected layout');
  return {
    getLayoutItem: layout.getLayoutItem,
    mainRect: layout.mainRect,
    mainStyles: layout.mainStyles
  };
}

const {createVNode:_createVNode$a,mergeProps:_mergeProps$7} = await importShared('vue');
const {mergeProps: mergeProps$1,nextTick: nextTick$5,ref: ref$5,watch: watch$3} = await importShared('vue');
const makeVDialogProps = propsFactory({
  fullscreen: Boolean,
  scrollable: Boolean,
  ...omit(makeVOverlayProps({
    captureFocus: true,
    origin: 'center center',
    scrollStrategy: 'block',
    transition: {
      component: VDialogTransition
    },
    zIndex: 2400,
    retainFocus: true
  }), ['disableInitialFocus'])
}, 'VDialog');
const VDialog = genericComponent()({
  name: 'VDialog',
  props: makeVDialogProps(),
  emits: {
    'update:modelValue': value => true,
    afterEnter: () => true,
    afterLeave: () => true
  },
  setup(props, _ref) {
    let {
      emit,
      slots
    } = _ref;
    const isActive = useProxiedModel(props, 'modelValue');
    const {
      scopeId
    } = useScopeId();
    const overlay = ref$5();
    function onAfterEnter() {
      emit('afterEnter');
      if ((props.scrim || props.retainFocus) && overlay.value?.contentEl && !overlay.value.contentEl.contains(getActiveElement())) {
        overlay.value.contentEl.focus({
          preventScroll: true
        });
      }
    }
    function onAfterLeave() {
      emit('afterLeave');
    }
    watch$3(isActive, async val => {
      if (!val) {
        await nextTick$5();
        overlay.value?.activatorEl?.focus({
          preventScroll: true
        });
      }
    });
    useRender(() => {
      const overlayProps = VOverlay.filterProps(props);
      const activatorProps = mergeProps$1({
        'aria-haspopup': 'dialog'
      }, props.activatorProps);
      const contentProps = mergeProps$1({
        tabindex: -1
      }, props.contentProps);
      return _createVNode$a(VOverlay, _mergeProps$7({
        "ref": overlay,
        "class": ['v-dialog', {
          'v-dialog--fullscreen': props.fullscreen,
          'v-dialog--scrollable': props.scrollable
        }, props.class],
        "style": props.style
      }, overlayProps, {
        "modelValue": isActive.value,
        "onUpdate:modelValue": $event => isActive.value = $event,
        "aria-modal": "true",
        "activatorProps": activatorProps,
        "contentProps": contentProps,
        "height": !props.fullscreen ? props.height : undefined,
        "width": !props.fullscreen ? props.width : undefined,
        "maxHeight": !props.fullscreen ? props.maxHeight : undefined,
        "maxWidth": !props.fullscreen ? props.maxWidth : undefined,
        "role": "dialog",
        "onAfterEnter": onAfterEnter,
        "onAfterLeave": onAfterLeave
      }, scopeId), {
        activator: slots.activator,
        default: function () {
          for (var _len = arguments.length, args = new Array(_len), _key = 0; _key < _len; _key++) {
            args[_key] = arguments[_key];
          }
          return _createVNode$a(VDefaultsProvider, {
            "root": "VDialog"
          }, {
            default: () => [slots.default?.(...args)]
          });
        }
      });
    });
    return forwardRefs({}, overlay);
  }
});

// Utilities
const handleGesture = wrapper => {
  const {
    touchstartX,
    touchendX,
    touchstartY,
    touchendY
  } = wrapper;
  const dirRatio = 0.5;
  const minDistance = 16;
  wrapper.offsetX = touchendX - touchstartX;
  wrapper.offsetY = touchendY - touchstartY;
  if (Math.abs(wrapper.offsetY) < dirRatio * Math.abs(wrapper.offsetX)) {
    wrapper.left && touchendX < touchstartX - minDistance && wrapper.left(wrapper);
    wrapper.right && touchendX > touchstartX + minDistance && wrapper.right(wrapper);
  }
  if (Math.abs(wrapper.offsetX) < dirRatio * Math.abs(wrapper.offsetY)) {
    wrapper.up && touchendY < touchstartY - minDistance && wrapper.up(wrapper);
    wrapper.down && touchendY > touchstartY + minDistance && wrapper.down(wrapper);
  }
};
function touchstart(event, wrapper) {
  const touch = event.changedTouches[0];
  wrapper.touchstartX = touch.clientX;
  wrapper.touchstartY = touch.clientY;
  wrapper.start?.({
    originalEvent: event,
    ...wrapper
  });
}
function touchend(event, wrapper) {
  const touch = event.changedTouches[0];
  wrapper.touchendX = touch.clientX;
  wrapper.touchendY = touch.clientY;
  wrapper.end?.({
    originalEvent: event,
    ...wrapper
  });
  handleGesture(wrapper);
}
function touchmove(event, wrapper) {
  const touch = event.changedTouches[0];
  wrapper.touchmoveX = touch.clientX;
  wrapper.touchmoveY = touch.clientY;
  wrapper.move?.({
    originalEvent: event,
    ...wrapper
  });
}
function createHandlers() {
  let value = arguments.length > 0 && arguments[0] !== undefined ? arguments[0] : {};
  const wrapper = {
    touchstartX: 0,
    touchstartY: 0,
    touchendX: 0,
    touchendY: 0,
    touchmoveX: 0,
    touchmoveY: 0,
    offsetX: 0,
    offsetY: 0,
    left: value.left,
    right: value.right,
    up: value.up,
    down: value.down,
    start: value.start,
    move: value.move,
    end: value.end
  };
  return {
    touchstart: e => touchstart(e, wrapper),
    touchend: e => touchend(e, wrapper),
    touchmove: e => touchmove(e, wrapper)
  };
}
function mounted(el, binding) {
  const value = binding.value;
  const target = value?.parent ? el.parentElement : el;
  const options = value?.options ?? {
    passive: true
  };
  const uid = binding.instance?.$.uid; // TODO: use custom uid generator

  if (!target || uid === undefined) return;
  const handlers = createHandlers(binding.value);
  target._touchHandlers = target._touchHandlers ?? Object.create(null);
  target._touchHandlers[uid] = handlers;
  keys(handlers).forEach(eventName => {
    target.addEventListener(eventName, handlers[eventName], options);
  });
}
function unmounted(el, binding) {
  const target = binding.value?.parent ? el.parentElement : el;
  const uid = binding.instance?.$.uid;
  if (!target?._touchHandlers || uid === undefined) return;
  const handlers = target._touchHandlers[uid];

  // guard against double teardown: e.g. router & suspence racing
  if (!handlers) return;
  keys(handlers).forEach(eventName => {
    target.removeEventListener(eventName, handlers[eventName]);
  });
  delete target._touchHandlers[uid];
  if (!keys(target._touchHandlers).length) {
    // only relevant if we keep `parent: boolean`
    delete target._touchHandlers;
  }
}
const Touch = {
  mounted,
  unmounted
};

const {createVNode:_createVNode$9,createElementVNode:_createElementVNode$7,normalizeClass:_normalizeClass$5,normalizeStyle:_normalizeStyle$4,withDirectives:_withDirectives$1} = await importShared('vue');
const {computed: computed$7,nextTick: nextTick$4,provide,ref: ref$4,shallowRef: shallowRef$3,toRef: toRef$2,watch: watch$2} = await importShared('vue');
const VWindowSymbol = Symbol.for('vuetify:v-window');
const VWindowGroupSymbol = Symbol.for('vuetify:v-window-group');
const makeVWindowProps = propsFactory({
  continuous: Boolean,
  nextIcon: {
    type: [Boolean, String, Function, Object],
    default: '$next'
  },
  prevIcon: {
    type: [Boolean, String, Function, Object],
    default: '$prev'
  },
  reverse: Boolean,
  showArrows: {
    type: [Boolean, String],
    validator: v => typeof v === 'boolean' || v === 'hover'
  },
  verticalArrows: [Boolean, String],
  touch: {
    type: [Object, Boolean],
    default: undefined
  },
  direction: {
    type: String,
    default: 'horizontal'
  },
  modelValue: null,
  disabled: Boolean,
  selectedClass: {
    type: String,
    default: 'v-window-item--active'
  },
  // TODO: mandatory should probably not be exposed but do this for now
  mandatory: {
    type: [Boolean, String],
    default: 'force'
  },
  crossfade: Boolean,
  transitionDuration: Number,
  ...makeComponentProps(),
  ...makeTagProps(),
  ...makeThemeProps()
}, 'VWindow');
const VWindow = genericComponent()({
  name: 'VWindow',
  directives: {
    vTouch: Touch
  },
  props: makeVWindowProps(),
  emits: {
    'update:modelValue': value => true
  },
  setup(props, _ref) {
    let {
      slots
    } = _ref;
    const {
      themeClasses
    } = provideTheme(props);
    const {
      isRtl
    } = useRtl();
    const {
      t
    } = useLocale();
    const group = useGroup(props, VWindowGroupSymbol);
    const rootRef = ref$4();
    const isRtlReverse = computed$7(() => isRtl.value ? !props.reverse : props.reverse);
    const isReversed = shallowRef$3(false);
    const transition = computed$7(() => {
      if (props.crossfade) {
        return 'v-window-crossfade-transition';
      }
      const axis = props.direction === 'vertical' ? 'y' : 'x';
      const reverse = isRtlReverse.value ? !isReversed.value : isReversed.value;
      const direction = reverse ? '-reverse' : '';
      return `v-window-${axis}${direction}-transition`;
    });
    const transitionCount = shallowRef$3(0);
    const transitionHeight = ref$4(undefined);
    const activeIndex = computed$7(() => {
      return group.items.value.findIndex(item => group.selected.value.includes(item.id));
    });

    // Fix for https://github.com/vuetifyjs/vuetify/issues/18447
    watch$2(activeIndex, (newVal, oldVal) => {
      let scrollableParent;
      const savedScrollPosition = {
        left: 0,
        top: 0
      };
      if (IN_BROWSER && oldVal >= 0) {
        scrollableParent = getScrollParent(rootRef.value);
        savedScrollPosition.left = scrollableParent?.scrollLeft;
        savedScrollPosition.top = scrollableParent?.scrollTop;
      }
      const itemsLength = group.items.value.length;
      const lastIndex = itemsLength - 1;
      if (itemsLength <= 2) {
        isReversed.value = newVal < oldVal;
      } else if (newVal === lastIndex && oldVal === 0) {
        isReversed.value = false;
      } else if (newVal === 0 && oldVal === lastIndex) {
        isReversed.value = true;
      } else {
        isReversed.value = newVal < oldVal;
      }
      nextTick$4(() => {
        if (!IN_BROWSER || !scrollableParent) return;
        const currentScrollY = scrollableParent.scrollTop;
        if (currentScrollY !== savedScrollPosition.top) {
          scrollableParent.scrollTo({
            ...savedScrollPosition,
            behavior: 'instant'
          });
        }
        requestAnimationFrame(() => {
          if (!scrollableParent) return;
          const rafScrollY = scrollableParent.scrollTop;
          if (rafScrollY !== savedScrollPosition.top) {
            scrollableParent.scrollTo({
              ...savedScrollPosition,
              behavior: 'instant'
            });
          }
        });
      });
    }, {
      flush: 'sync'
    }); // Run synchronously before DOM updates

    provide(VWindowSymbol, {
      transition,
      isReversed,
      transitionCount,
      transitionHeight,
      rootRef
    });
    const canMoveBack = toRef$2(() => props.continuous || activeIndex.value !== 0);
    const canMoveForward = toRef$2(() => props.continuous || activeIndex.value !== group.items.value.length - 1);
    function prev() {
      canMoveBack.value && group.prev();
    }
    function next() {
      canMoveForward.value && group.next();
    }
    const arrows = computed$7(() => {
      const arrows = [];
      const prevProps = {
        icon: isRtl.value ? props.nextIcon : props.prevIcon,
        class: `v-window__${isRtlReverse.value ? 'right' : 'left'}`,
        onClick: group.prev,
        'aria-label': t('$vuetify.carousel.prev')
      };
      arrows.push(canMoveBack.value ? slots.prev ? slots.prev({
        props: prevProps
      }) : _createVNode$9(VBtn, prevProps, null) : _createElementVNode$7("div", null, null));
      const nextProps = {
        icon: isRtl.value ? props.prevIcon : props.nextIcon,
        class: `v-window__${isRtlReverse.value ? 'left' : 'right'}`,
        onClick: group.next,
        'aria-label': t('$vuetify.carousel.next')
      };
      arrows.push(canMoveForward.value ? slots.next ? slots.next({
        props: nextProps
      }) : _createVNode$9(VBtn, nextProps, null) : _createElementVNode$7("div", null, null));
      return arrows;
    });
    const touchOptions = computed$7(() => {
      if (props.touch === false) return props.touch;
      const options = {
        left: () => {
          isRtlReverse.value ? prev() : next();
        },
        right: () => {
          isRtlReverse.value ? next() : prev();
        },
        start: _ref2 => {
          let {
            originalEvent
          } = _ref2;
          originalEvent.stopPropagation();
        }
      };
      return {
        ...options,
        ...(props.touch === true ? {} : props.touch)
      };
    });
    function onKeyDown(e) {
      if (props.direction === 'horizontal' && e.key === 'ArrowLeft' || props.direction === 'vertical' && e.key === 'ArrowUp') {
        e.preventDefault();
        prev();
        nextTick$4(() => {
          canMoveBack.value ? focusArrow(0) : focusArrow(1);
        });
      }
      if (props.direction === 'horizontal' && e.key === 'ArrowRight' || props.direction === 'vertical' && e.key === 'ArrowDown') {
        e.preventDefault();
        next();
        nextTick$4(() => {
          canMoveForward.value ? focusArrow(1) : focusArrow(0);
        });
      }
    }
    function focusArrow(index) {
      const arrow = arrows.value[index];
      if (!arrow) return;
      const arrowEl = Array.isArray(arrow) ? arrow[0] : arrow;
      arrowEl.el?.focus();
    }
    useRender(() => _withDirectives$1(_createVNode$9(props.tag, {
      "ref": rootRef,
      "class": _normalizeClass$5(['v-window', {
        'v-window--show-arrows-on-hover': props.showArrows === 'hover',
        'v-window--vertical-arrows': !!props.verticalArrows,
        'v-window--crossfade': !!props.crossfade
      }, themeClasses.value, props.class]),
      "style": _normalizeStyle$4([props.style, {
        '--v-window-transition-duration': !PREFERS_REDUCED_MOTION() ? convertToUnit(props.transitionDuration, 'ms') : null
      }])
    }, {
      default: () => [_createElementVNode$7("div", {
        "class": "v-window__container",
        "style": {
          height: transitionHeight.value
        }
      }, [slots.default?.({
        group
      }), props.showArrows !== false && _createElementVNode$7("div", {
        "class": _normalizeClass$5(['v-window__controls', {
          'v-window__controls--left': props.verticalArrows === 'left' || props.verticalArrows === true
        }, {
          'v-window__controls--right': props.verticalArrows === 'right'
        }]),
        "onKeydown": onKeyDown
      }, [arrows.value])]), slots.additional?.({
        group
      })]
    }), [[Touch, touchOptions.value]]));
    return {
      group
    };
  }
});

const {vShow:_vShow,normalizeClass:_normalizeClass$4,normalizeStyle:_normalizeStyle$3,createElementVNode:_createElementVNode$6,withDirectives:_withDirectives,createVNode:_createVNode$8} = await importShared('vue');
const {computed: computed$6,inject: inject$2,nextTick: nextTick$3,shallowRef: shallowRef$2} = await importShared('vue');
const makeVWindowItemProps = propsFactory({
  reverseTransition: {
    type: [Boolean, String],
    default: undefined
  },
  transition: {
    type: [Boolean, String],
    default: undefined
  },
  ...makeComponentProps(),
  ...makeGroupItemProps(),
  ...makeLazyProps()
}, 'VWindowItem');
const VWindowItem = genericComponent()({
  name: 'VWindowItem',
  directives: {
    vTouch: Touch
  },
  props: makeVWindowItemProps(),
  emits: {
    'group:selected': val => true
  },
  setup(props, _ref) {
    let {
      slots
    } = _ref;
    const window = inject$2(VWindowSymbol);
    const groupItem = useGroupItem(props, VWindowGroupSymbol);
    const {
      isBooted
    } = useSsrBoot();
    if (!window || !groupItem) throw new Error('[Vuetify] VWindowItem must be used inside VWindow');
    const isTransitioning = shallowRef$2(false);
    const hasTransition = computed$6(() => isBooted.value && (window.isReversed.value ? props.reverseTransition !== false : props.transition !== false));
    function onAfterTransition() {
      if (!isTransitioning.value || !window) {
        return;
      }

      // Finalize transition state.
      isTransitioning.value = false;
      if (window.transitionCount.value > 0) {
        window.transitionCount.value -= 1;

        // Remove container height if we are out of transition.
        if (window.transitionCount.value === 0) {
          window.transitionHeight.value = undefined;
        }
      }
    }
    function onBeforeTransition() {
      if (isTransitioning.value || !window) {
        return;
      }

      // Initialize transition state here.
      isTransitioning.value = true;
      if (window.transitionCount.value === 0) {
        // Set initial height for height transition.
        window.transitionHeight.value = convertToUnit(window.rootRef.value?.clientHeight);
      }
      window.transitionCount.value += 1;
    }
    function onTransitionCancelled() {
      onAfterTransition(); // This should have the same path as normal transition end.
    }
    function onEnterTransition(el) {
      if (!isTransitioning.value) {
        return;
      }
      nextTick$3(() => {
        // Do not set height if no transition or cancelled.
        if (!hasTransition.value || !isTransitioning.value || !window) {
          return;
        }

        // Set transition target height.
        window.transitionHeight.value = convertToUnit(el.clientHeight);
      });
    }
    const transition = computed$6(() => {
      const name = window.isReversed.value ? props.reverseTransition : props.transition;
      return !hasTransition.value ? false : {
        name: typeof name !== 'string' ? window.transition.value : name,
        onBeforeEnter: onBeforeTransition,
        onAfterEnter: onAfterTransition,
        onEnterCancelled: onTransitionCancelled,
        onBeforeLeave: onBeforeTransition,
        onAfterLeave: onAfterTransition,
        onLeaveCancelled: onTransitionCancelled,
        onEnter: onEnterTransition
      };
    });
    const {
      hasContent
    } = useLazy(props, groupItem.isSelected);
    useRender(() => _createVNode$8(MaybeTransition, {
      "transition": transition.value,
      "disabled": !isBooted.value
    }, {
      default: () => [_withDirectives(_createElementVNode$6("div", {
        "class": _normalizeClass$4(['v-window-item', groupItem.selectedClass.value, props.class]),
        "style": _normalizeStyle$3(props.style)
      }, [hasContent.value && slots.default?.()]), [[_vShow, groupItem.isSelected.value]])]
    }));
    return {
      groupItem
    };
  }
});

// Utilities
const {onBeforeUpdate,ref: ref$3} = await importShared('vue');


// Types

function useRefs() {
  const refs = ref$3([]);
  onBeforeUpdate(() => refs.value = []);
  function updateRef(e, i) {
    refs.value[i] = e;
  }
  return {
    refs,
    updateRef
  };
}

const {mergeProps:_mergeProps$6,createVNode:_createVNode$7,createElementVNode:_createElementVNode$5,normalizeClass:_normalizeClass$3,normalizeStyle:_normalizeStyle$2} = await importShared('vue');
const {computed: computed$5,nextTick: nextTick$2,shallowRef: shallowRef$1,toRef: toRef$1} = await importShared('vue');
const makeVPaginationProps = propsFactory({
  activeColor: String,
  start: {
    type: [Number, String],
    default: 1
  },
  modelValue: {
    type: Number,
    default: props => props.start
  },
  disabled: Boolean,
  length: {
    type: [Number, String],
    default: 1,
    validator: val => val % 1 === 0
  },
  totalVisible: [Number, String],
  firstIcon: {
    type: IconValue,
    default: '$first'
  },
  prevIcon: {
    type: IconValue,
    default: '$prev'
  },
  nextIcon: {
    type: IconValue,
    default: '$next'
  },
  lastIcon: {
    type: IconValue,
    default: '$last'
  },
  ariaLabel: {
    type: String,
    default: '$vuetify.pagination.ariaLabel.root'
  },
  pageAriaLabel: {
    type: String,
    default: '$vuetify.pagination.ariaLabel.page'
  },
  currentPageAriaLabel: {
    type: String,
    default: '$vuetify.pagination.ariaLabel.currentPage'
  },
  firstAriaLabel: {
    type: String,
    default: '$vuetify.pagination.ariaLabel.first'
  },
  previousAriaLabel: {
    type: String,
    default: '$vuetify.pagination.ariaLabel.previous'
  },
  nextAriaLabel: {
    type: String,
    default: '$vuetify.pagination.ariaLabel.next'
  },
  lastAriaLabel: {
    type: String,
    default: '$vuetify.pagination.ariaLabel.last'
  },
  ellipsis: {
    type: String,
    default: '...'
  },
  showFirstLastPage: Boolean,
  ...makeBorderProps(),
  ...makeComponentProps(),
  ...makeDensityProps(),
  ...makeElevationProps(),
  ...makeRoundedProps(),
  ...makeSizeProps(),
  ...makeTagProps({
    tag: 'nav'
  }),
  ...makeThemeProps(),
  ...makeVariantProps({
    variant: 'text'
  })
}, 'VPagination');
const VPagination = genericComponent()({
  name: 'VPagination',
  props: makeVPaginationProps(),
  emits: {
    'update:modelValue': value => true,
    first: value => true,
    prev: value => true,
    next: value => true,
    last: value => true
  },
  setup(props, _ref) {
    let {
      slots,
      emit
    } = _ref;
    const page = useProxiedModel(props, 'modelValue');
    const {
      t,
      n
    } = useLocale();
    const {
      isRtl
    } = useRtl();
    const {
      themeClasses
    } = provideTheme(props);
    const {
      width
    } = useDisplay();
    const maxButtons = shallowRef$1(-1);
    provideDefaults(undefined, {
      scoped: true
    });
    const {
      resizeRef
    } = useResizeObserver(entries => {
      if (!entries.length) return;
      const {
        target,
        contentRect
      } = entries[0];
      const firstItem = target.querySelector('.v-pagination__list > *');
      if (!firstItem) return;
      const totalWidth = contentRect.width;
      const itemWidth = firstItem.offsetWidth + parseFloat(getComputedStyle(firstItem).marginRight) * 2;
      maxButtons.value = getMax(totalWidth, itemWidth);
    });
    const length = computed$5(() => parseInt(props.length, 10));
    const start = computed$5(() => parseInt(props.start, 10));
    const totalVisible = computed$5(() => {
      if (props.totalVisible != null) return parseInt(props.totalVisible, 10);else if (maxButtons.value >= 0) return maxButtons.value;
      return getMax(width.value, 58);
    });
    function getMax(totalWidth, itemWidth) {
      const minButtons = props.showFirstLastPage ? 5 : 3;
      return Math.max(0, Math.floor(
      // Round to two decimal places to avoid floating point errors
      Number(((totalWidth - itemWidth * minButtons) / itemWidth).toFixed(2))));
    }
    const range = computed$5(() => {
      if (length.value <= 0 || isNaN(length.value) || length.value > Number.MAX_SAFE_INTEGER) return [];
      if (props.totalVisible == null && length.value < 3) {
        return createRange(length.value, start.value);
      }
      if (totalVisible.value <= 0) return [];else if (totalVisible.value === 1) return [page.value];
      if (length.value <= totalVisible.value) {
        return createRange(length.value, start.value);
      }
      const even = totalVisible.value % 2 === 0;
      const middle = even ? totalVisible.value / 2 : Math.floor(totalVisible.value / 2);
      const left = even ? middle : middle + 1;
      const right = length.value - middle;
      if (left - page.value >= 0) {
        return [...createRange(Math.max(1, totalVisible.value - 1), start.value), props.ellipsis, length.value];
      } else if (page.value - right >= (even ? 1 : 0)) {
        const rangeLength = totalVisible.value - 1;
        const rangeStart = length.value - rangeLength + start.value;
        return [start.value, props.ellipsis, ...createRange(rangeLength, rangeStart)];
      } else {
        const rangeLength = Math.max(1, totalVisible.value - 2);
        const rangeStart = rangeLength === 1 ? page.value : page.value - Math.ceil(rangeLength / 2) + start.value;
        return [start.value, props.ellipsis, ...createRange(rangeLength, rangeStart), props.ellipsis, length.value];
      }
    });

    // TODO: 'first' | 'prev' | 'next' | 'last' does not work here?
    function setValue(e, value, event) {
      e.preventDefault();
      page.value = value;
      event && emit(event, value);
    }
    const {
      refs,
      updateRef
    } = useRefs();
    provideDefaults({
      VPaginationBtn: {
        color: toRef$1(() => props.color),
        border: toRef$1(() => props.border),
        density: toRef$1(() => props.density),
        size: toRef$1(() => props.size),
        variant: toRef$1(() => props.variant),
        rounded: toRef$1(() => props.rounded),
        elevation: toRef$1(() => props.elevation)
      }
    });
    const items = computed$5(() => {
      return range.value.map((item, index) => {
        const ref = e => updateRef(e, index);
        if (typeof item === 'string') {
          return {
            isActive: false,
            key: `ellipsis-${index}`,
            page: item,
            props: {
              ref,
              ellipsis: true,
              icon: true,
              disabled: true
            }
          };
        } else {
          const isActive = item === page.value;
          return {
            isActive,
            key: item,
            page: n(item),
            props: {
              ref,
              ellipsis: false,
              icon: true,
              disabled: !!props.disabled || Number(props.length) < 2,
              color: isActive ? props.activeColor : props.color,
              'aria-current': isActive,
              'aria-label': t(isActive ? props.currentPageAriaLabel : props.pageAriaLabel, item),
              onClick: e => setValue(e, item)
            }
          };
        }
      });
    });
    const controls = computed$5(() => {
      const prevDisabled = !!props.disabled || page.value <= start.value;
      const nextDisabled = !!props.disabled || page.value >= start.value + length.value - 1;
      return {
        first: props.showFirstLastPage ? {
          icon: isRtl.value ? props.lastIcon : props.firstIcon,
          onClick: e => setValue(e, start.value, 'first'),
          disabled: prevDisabled,
          'aria-label': t(props.firstAriaLabel),
          'aria-disabled': prevDisabled
        } : undefined,
        prev: {
          icon: isRtl.value ? props.nextIcon : props.prevIcon,
          onClick: e => setValue(e, page.value - 1, 'prev'),
          disabled: prevDisabled,
          'aria-label': t(props.previousAriaLabel),
          'aria-disabled': prevDisabled
        },
        next: {
          icon: isRtl.value ? props.prevIcon : props.nextIcon,
          onClick: e => setValue(e, page.value + 1, 'next'),
          disabled: nextDisabled,
          'aria-label': t(props.nextAriaLabel),
          'aria-disabled': nextDisabled
        },
        last: props.showFirstLastPage ? {
          icon: isRtl.value ? props.firstIcon : props.lastIcon,
          onClick: e => setValue(e, start.value + length.value - 1, 'last'),
          disabled: nextDisabled,
          'aria-label': t(props.lastAriaLabel),
          'aria-disabled': nextDisabled
        } : undefined
      };
    });
    function updateFocus() {
      const currentIndex = page.value - start.value;
      refs.value[currentIndex]?.$el.focus();
    }
    function onKeydown(e) {
      if (e.key === keyValues.left && !props.disabled && page.value > Number(props.start)) {
        page.value = page.value - 1;
        nextTick$2(updateFocus);
      } else if (e.key === keyValues.right && !props.disabled && page.value < start.value + length.value - 1) {
        page.value = page.value + 1;
        nextTick$2(updateFocus);
      }
    }
    useRender(() => _createVNode$7(props.tag, {
      "ref": resizeRef,
      "class": _normalizeClass$3(['v-pagination', themeClasses.value, props.class]),
      "style": _normalizeStyle$2(props.style),
      "role": "navigation",
      "aria-label": t(props.ariaLabel),
      "onKeydown": onKeydown,
      "data-test": "v-pagination-root"
    }, {
      default: () => [_createElementVNode$5("ul", {
        "class": "v-pagination__list"
      }, [props.showFirstLastPage && _createElementVNode$5("li", {
        "key": "first",
        "class": "v-pagination__first",
        "data-test": "v-pagination-first"
      }, [slots.first ? slots.first(controls.value.first) : _createVNode$7(VBtn, _mergeProps$6({
        "_as": "VPaginationBtn"
      }, controls.value.first), null)]), _createElementVNode$5("li", {
        "key": "prev",
        "class": "v-pagination__prev",
        "data-test": "v-pagination-prev"
      }, [slots.prev ? slots.prev(controls.value.prev) : _createVNode$7(VBtn, _mergeProps$6({
        "_as": "VPaginationBtn"
      }, controls.value.prev), null)]), items.value.map((item, index) => _createElementVNode$5("li", {
        "key": item.key,
        "class": _normalizeClass$3(['v-pagination__item', {
          'v-pagination__item--is-active': item.isActive
        }]),
        "data-test": "v-pagination-item"
      }, [slots.item ? slots.item(item) : _createVNode$7(VBtn, _mergeProps$6({
        "_as": "VPaginationBtn"
      }, item.props), {
        default: () => [item.page]
      })])), _createElementVNode$5("li", {
        "key": "next",
        "class": "v-pagination__next",
        "data-test": "v-pagination-next"
      }, [slots.next ? slots.next(controls.value.next) : _createVNode$7(VBtn, _mergeProps$6({
        "_as": "VPaginationBtn"
      }, controls.value.next), null)]), props.showFirstLastPage && _createElementVNode$5("li", {
        "key": "last",
        "class": "v-pagination__last",
        "data-test": "v-pagination-last"
      }, [slots.last ? slots.last(controls.value.last) : _createVNode$7(VBtn, _mergeProps$6({
        "_as": "VPaginationBtn"
      }, controls.value.last), null)])])]
    }));
    return {};
  }
});

const {createElementVNode:_createElementVNode$4,normalizeClass:_normalizeClass$2,normalizeStyle:_normalizeStyle$1,createVNode:_createVNode$6} = await importShared('vue');
const makeVTableProps = propsFactory({
  fixedHeader: Boolean,
  fixedFooter: Boolean,
  height: [Number, String],
  hover: Boolean,
  striped: {
    type: String,
    default: null,
    validator: v => ['even', 'odd'].includes(v)
  },
  ...makeComponentProps(),
  ...makeDensityProps(),
  ...makeTagProps(),
  ...makeThemeProps()
}, 'VTable');
const VTable = genericComponent()({
  name: 'VTable',
  props: makeVTableProps(),
  setup(props, _ref) {
    let {
      slots,
      emit
    } = _ref;
    const {
      themeClasses
    } = provideTheme(props);
    const {
      densityClasses
    } = useDensity(props);
    useRender(() => _createVNode$6(props.tag, {
      "class": _normalizeClass$2(['v-table', {
        'v-table--fixed-height': !!props.height,
        'v-table--fixed-header': props.fixedHeader,
        'v-table--fixed-footer': props.fixedFooter,
        'v-table--has-top': !!slots.top,
        'v-table--has-bottom': !!slots.bottom,
        'v-table--hover': props.hover,
        'v-table--striped-even': props.striped === 'even',
        'v-table--striped-odd': props.striped === 'odd'
      }, themeClasses.value, densityClasses.value, props.class]),
      "style": _normalizeStyle$1(props.style)
    }, {
      default: () => [slots.top?.(), slots.default ? _createElementVNode$4("div", {
        "class": "v-table__wrapper",
        "style": {
          height: convertToUnit(props.height)
        }
      }, [_createElementVNode$4("table", null, [slots.default()])]) : slots.wrapper?.(), slots.bottom?.()]
    }));
    return {};
  }
});

const {createVNode:_createVNode$5,createElementVNode:_createElementVNode$3,mergeProps:_mergeProps$5} = await importShared('vue');
const {computed: computed$4,inject: inject$1,mergeProps,nextTick: nextTick$1,onMounted: onMounted$1,onScopeDispose,ref: ref$2,shallowRef,watch: watch$1,watchEffect} = await importShared('vue');
function useCountdown(milliseconds) {
  const time = shallowRef(milliseconds());
  let timer = -1;
  function clear() {
    clearInterval(timer);
  }
  function reset() {
    clear();
    nextTick$1(() => time.value = milliseconds());
  }
  function start(el) {
    const style = el ? getComputedStyle(el) : {
      transitionDuration: 0.2
    };
    const interval = parseFloat(style.transitionDuration) * 1000 || 200;
    clear();
    if (time.value <= 0) return;
    const startTime = performance.now();
    timer = window.setInterval(() => {
      const elapsed = performance.now() - startTime + interval;
      time.value = Math.max(milliseconds() - elapsed, 0);
      if (time.value <= 0) clear();
    }, interval);
  }
  onScopeDispose(clear);
  return {
    clear,
    time,
    start,
    reset
  };
}
const makeVSnackbarProps = propsFactory({
  /* @deprecated */
  multiLine: Boolean,
  text: String,
  timer: [Boolean, String],
  timeout: {
    type: [Number, String],
    default: 5000
  },
  vertical: Boolean,
  ...makeLocationProps({
    location: 'bottom'
  }),
  ...makePositionProps(),
  ...makeRoundedProps(),
  ...makeVariantProps(),
  ...makeThemeProps(),
  ...omit(makeVOverlayProps({
    transition: 'v-snackbar-transition'
  }), ['persistent', 'noClickAnimation', 'retainFocus', 'captureFocus', 'disableInitialFocus', 'scrim', 'scrollStrategy', 'stickToTarget', 'viewportMargin'])
}, 'VSnackbar');
const VSnackbar = genericComponent()({
  name: 'VSnackbar',
  props: makeVSnackbarProps(),
  emits: {
    'update:modelValue': v => true
  },
  setup(props, _ref) {
    let {
      slots
    } = _ref;
    const isActive = useProxiedModel(props, 'modelValue');
    const {
      positionClasses
    } = usePosition(props);
    const {
      scopeId
    } = useScopeId();
    const {
      themeClasses
    } = provideTheme(props);
    const {
      colorClasses,
      colorStyles,
      variantClasses
    } = useVariant(props);
    const {
      roundedClasses
    } = useRounded(props);
    const countdown = useCountdown(() => Number(props.timeout));
    const overlay = ref$2();
    const timerRef = ref$2();
    const isHovering = shallowRef(false);
    const startY = shallowRef(0);
    const mainStyles = ref$2();
    const hasLayout = inject$1(VuetifyLayoutKey, undefined);
    useToggleScope(() => !!hasLayout, () => {
      const layout = useLayout();
      watchEffect(() => {
        mainStyles.value = layout.mainStyles.value;
      });
    });
    watch$1(isActive, startTimeout);
    watch$1(() => props.timeout, startTimeout);
    onMounted$1(() => {
      if (isActive.value) startTimeout();
    });
    let activeTimeout = -1;
    function startTimeout() {
      countdown.reset();
      window.clearTimeout(activeTimeout);
      const timeout = Number(props.timeout);
      if (!isActive.value || timeout === -1) return;
      const element = refElement(timerRef.value);
      countdown.start(element);
      activeTimeout = window.setTimeout(() => {
        isActive.value = false;
      }, timeout);
    }
    function clearTimeout() {
      countdown.reset();
      window.clearTimeout(activeTimeout);
    }
    function onPointerenter() {
      isHovering.value = true;
      clearTimeout();
    }
    function onPointerleave() {
      isHovering.value = false;
      startTimeout();
    }
    function onTouchstart(event) {
      startY.value = event.touches[0].clientY;
    }
    function onTouchend(event) {
      if (Math.abs(startY.value - event.changedTouches[0].clientY) > 50) {
        isActive.value = false;
      }
    }
    function onAfterLeave() {
      if (isHovering.value) onPointerleave();
    }
    const locationClasses = computed$4(() => {
      return props.location.split(' ').reduce((acc, loc) => {
        acc[`v-snackbar--${loc}`] = true;
        return acc;
      }, {});
    });
    useRender(() => {
      const overlayProps = VOverlay.filterProps(props);
      const hasContent = !!(slots.default || slots.text || props.text);
      return _createVNode$5(VOverlay, _mergeProps$5({
        "ref": overlay,
        "class": ['v-snackbar', {
          'v-snackbar--active': isActive.value,
          'v-snackbar--multi-line': props.multiLine && !props.vertical,
          'v-snackbar--timer': !!props.timer,
          'v-snackbar--vertical': props.vertical
        }, locationClasses.value, positionClasses.value, props.class],
        "style": [mainStyles.value, props.style]
      }, overlayProps, {
        "modelValue": isActive.value,
        "onUpdate:modelValue": $event => isActive.value = $event,
        "contentProps": mergeProps({
          class: ['v-snackbar__wrapper', themeClasses.value, colorClasses.value, roundedClasses.value, variantClasses.value],
          style: [colorStyles.value],
          onPointerenter,
          onPointerleave
        }, overlayProps.contentProps),
        "persistent": true,
        "noClickAnimation": true,
        "scrim": false,
        "scrollStrategy": "none",
        "_disableGlobalStack": true,
        "onTouchstartPassive": onTouchstart,
        "onTouchend": onTouchend,
        "onAfterLeave": onAfterLeave
      }, scopeId), {
        default: () => [genOverlays(false, 'v-snackbar'), props.timer && !isHovering.value && _createElementVNode$3("div", {
          "key": "timer",
          "class": "v-snackbar__timer"
        }, [_createVNode$5(VProgressLinear, {
          "ref": timerRef,
          "color": typeof props.timer === 'string' ? props.timer : 'info',
          "max": props.timeout,
          "modelValue": countdown.time.value
        }, null)]), hasContent && _createElementVNode$3("div", {
          "key": "content",
          "class": "v-snackbar__content",
          "role": "status",
          "aria-live": "polite"
        }, [slots.text?.() ?? props.text, slots.default?.()]), slots.actions && _createVNode$5(VDefaultsProvider, {
          "defaults": {
            VBtn: {
              variant: 'text',
              ripple: false,
              slim: true
            }
          }
        }, {
          default: () => [_createElementVNode$3("div", {
            "class": "v-snackbar__actions"
          }, [slots.actions({
            isActive
          })])]
        })],
        activator: slots.activator
      });
    });
    return forwardRefs({}, overlay);
  }
});

// Types

const VTabsSymbol = Symbol.for('vuetify:v-tabs');

const {Fragment:_Fragment$2,normalizeClass:_normalizeClass$1,normalizeStyle:_normalizeStyle,createElementVNode:_createElementVNode$2,mergeProps:_mergeProps$4,createVNode:_createVNode$4} = await importShared('vue');
const {computed: computed$3,ref: ref$1} = await importShared('vue');
const makeVTabProps = propsFactory({
  fixed: Boolean,
  sliderColor: String,
  sliderTransition: String,
  sliderTransitionDuration: [String, Number],
  hideSlider: Boolean,
  inset: Boolean,
  direction: {
    type: String,
    default: 'horizontal'
  },
  ...omit(makeVBtnProps({
    selectedClass: 'v-tab--selected',
    variant: 'text'
  }), ['active', 'block', 'flat', 'location', 'position', 'symbol'])
}, 'VTab');
const VTab = genericComponent()({
  name: 'VTab',
  props: makeVTabProps(),
  setup(props, _ref) {
    let {
      slots,
      attrs
    } = _ref;
    const {
      textColorClasses: sliderColorClasses,
      textColorStyles: sliderColorStyles
    } = useTextColor(() => props.sliderColor);
    const {
      backgroundColorClasses: insetColorClasses,
      backgroundColorStyles: insetColorStyles
    } = useBackgroundColor(() => props.sliderColor);
    const rootEl = ref$1();
    const sliderEl = ref$1();
    const isHorizontal = computed$3(() => props.direction === 'horizontal');
    const isSelected = computed$3(() => rootEl.value?.group?.isSelected.value ?? false);
    function fade(nextEl, prevEl) {
      return {
        opacity: [0, 1]
      };
    }
    function grow(nextEl, prevEl) {
      return props.direction === 'vertical' ? {
        transform: ['scaleY(0)', 'scaleY(1)']
      } : {
        transform: ['scaleX(0)', 'scaleX(1)']
      };
    }
    function shift(nextEl, prevEl) {
      const prevBox = prevEl.getBoundingClientRect();
      const nextBox = nextEl.getBoundingClientRect();
      const xy = isHorizontal.value ? 'x' : 'y';
      const XY = isHorizontal.value ? 'X' : 'Y';
      const rightBottom = isHorizontal.value ? 'right' : 'bottom';
      const widthHeight = isHorizontal.value ? 'width' : 'height';
      const prevPos = prevBox[xy];
      const nextPos = nextBox[xy];
      const delta = prevPos > nextPos ? prevBox[rightBottom] - nextBox[rightBottom] : prevBox[xy] - nextBox[xy];
      const origin = Math.sign(delta) > 0 ? isHorizontal.value ? 'right' : 'bottom' : Math.sign(delta) < 0 ? isHorizontal.value ? 'left' : 'top' : 'center';
      const size = Math.abs(delta) + (Math.sign(delta) < 0 ? prevBox[widthHeight] : nextBox[widthHeight]);
      const scale = size / Math.max(prevBox[widthHeight], nextBox[widthHeight]) || 0;
      const initialScale = prevBox[widthHeight] / nextBox[widthHeight] || 0;
      const sigma = 1.5;
      return {
        transform: [`translate${XY}(${delta}px) scale${XY}(${initialScale})`, `translate${XY}(${delta / sigma}px) scale${XY}(${(scale - 1) / sigma + 1})`, 'none'],
        transformOrigin: Array(3).fill(origin)
      };
    }
    function updateSlider(_ref2) {
      let {
        value
      } = _ref2;
      if (value) {
        const prevEl = rootEl.value?.$el.parentElement?.querySelector('.v-tab--selected .v-tab__slider');
        const nextEl = sliderEl.value;
        if (!prevEl || !nextEl) return;
        const color = getComputedStyle(prevEl).backgroundColor;
        const keyframes = {
          fade,
          grow,
          shift
        }[props.sliderTransition ?? 'shift'] ?? shift;
        const duration = Number(props.sliderTransitionDuration) || ({
          fade: 400,
          grow: 350,
          shift: 225
        }[props.sliderTransition ?? 'shift'] ?? 225);
        animate(nextEl, {
          backgroundColor: [color, color],
          ...keyframes(nextEl, prevEl)
        }, {
          duration,
          easing: standardEasing
        });
      }
    }
    useRender(() => {
      const btnProps = VBtn.filterProps(props);
      return _createVNode$4(VBtn, _mergeProps$4({
        "symbol": VTabsSymbol,
        "ref": rootEl,
        "class": ['v-tab', props.class, isSelected.value && props.inset ? insetColorClasses.value : []],
        "style": [props.style, isSelected.value && props.inset ? insetColorStyles.value : [], {
          backgroundColor: isSelected.value && props.inset ? 'transparent !important' : undefined
        }],
        "tabindex": isSelected.value ? 0 : -1,
        "role": "tab",
        "aria-selected": String(isSelected.value),
        "active": false
      }, btnProps, attrs, {
        "block": props.fixed,
        "maxWidth": props.fixed ? 300 : undefined,
        "onGroup:selected": updateSlider
      }), {
        ...slots,
        default: () => _createElementVNode$2(_Fragment$2, null, [slots.default?.() ?? props.text, !props.hideSlider && _createElementVNode$2("div", {
          "ref": sliderEl,
          "class": _normalizeClass$1(['v-tab__slider', props.inset ? insetColorClasses.value : sliderColorClasses.value]),
          "style": _normalizeStyle([sliderColorStyles.value, props.inset ? insetColorStyles.value : sliderColorClasses.value])
        }, null)])
      });
    });
    return forwardRefs({}, rootEl);
  }
});

const {mergeProps:_mergeProps$3,createVNode:_createVNode$3} = await importShared('vue');
const {computed: computed$2,inject} = await importShared('vue');
const makeVTabsWindowProps = propsFactory({
  ...omit(makeVWindowProps(), ['continuous', 'nextIcon', 'prevIcon', 'showArrows', 'touch', 'mandatory'])
}, 'VTabsWindow');
const VTabsWindow = genericComponent()({
  name: 'VTabsWindow',
  props: makeVTabsWindowProps(),
  emits: {
    'update:modelValue': v => true
  },
  setup(props, _ref) {
    let {
      slots
    } = _ref;
    const group = inject(VTabsSymbol, null);
    const _model = useProxiedModel(props, 'modelValue');
    const model = computed$2({
      get() {
        // Always return modelValue if defined
        // or if not within a VTabs group
        if (_model.value != null || !group) return _model.value;

        // If inside of a VTabs, find the currently selected
        // item by id. Item value may be assigned by its index
        return group.items.value.find(item => group.selected.value.includes(item.id))?.value;
      },
      set(val) {
        _model.value = val;
      }
    });
    useRender(() => {
      const windowProps = VWindow.filterProps(props);
      return _createVNode$3(VWindow, _mergeProps$3({
        "_as": "VTabsWindow"
      }, windowProps, {
        "modelValue": model.value,
        "onUpdate:modelValue": $event => model.value = $event,
        "class": ['v-tabs-window', props.class],
        "style": props.style,
        "mandatory": false,
        "touch": false
      }), slots);
    });
    return {};
  }
});

const {mergeProps:_mergeProps$2,createVNode:_createVNode$2} = await importShared('vue');
const makeVTabsWindowItemProps = propsFactory({
  ...makeVWindowItemProps()
}, 'VTabsWindowItem');
const VTabsWindowItem = genericComponent()({
  name: 'VTabsWindowItem',
  props: makeVTabsWindowItemProps(),
  setup(props, _ref) {
    let {
      slots
    } = _ref;
    useRender(() => {
      const windowItemProps = VWindowItem.filterProps(props);
      return _createVNode$2(VWindowItem, _mergeProps$2({
        "_as": "VTabsWindowItem"
      }, windowItemProps, {
        "class": ['v-tabs-window-item', props.class],
        "style": props.style
      }), slots);
    });
    return {};
  }
});

const {Fragment:_Fragment$1,mergeProps:_mergeProps$1,createVNode:_createVNode$1,createElementVNode:_createElementVNode$1} = await importShared('vue');
const {computed: computed$1,toRef} = await importShared('vue');
function parseItems(items) {
  if (!items) return [];
  return items.map(item => {
    if (!isObject(item)) return {
      text: item,
      value: item
    };
    return item;
  });
}
const makeVTabsProps = propsFactory({
  alignTabs: {
    type: String,
    default: 'start'
  },
  color: String,
  fixedTabs: Boolean,
  items: {
    type: Array,
    default: () => []
  },
  stacked: Boolean,
  bgColor: String,
  grow: Boolean,
  height: {
    type: [Number, String],
    default: undefined
  },
  hideSlider: Boolean,
  inset: Boolean,
  insetPadding: [String, Number],
  insetRadius: [String, Number],
  sliderColor: String,
  ...pick(makeVTabProps(), ['spaced', 'sliderTransition', 'sliderTransitionDuration']),
  ...makeVSlideGroupProps({
    mandatory: 'force',
    selectedClass: 'v-tab-item--selected'
  }),
  ...makeDensityProps(),
  ...makeTagProps()
}, 'VTabs');
const VTabs = genericComponent()({
  name: 'VTabs',
  props: makeVTabsProps(),
  emits: {
    'update:modelValue': v => true
  },
  setup(props, _ref) {
    let {
      attrs,
      slots
    } = _ref;
    const model = useProxiedModel(props, 'modelValue');
    const items = computed$1(() => parseItems(props.items));
    const {
      densityClasses
    } = useDensity(props);
    const {
      backgroundColorClasses,
      backgroundColorStyles
    } = useBackgroundColor(() => props.bgColor);
    const {
      scopeId
    } = useScopeId();
    provideDefaults({
      VTab: {
        color: toRef(props, 'color'),
        direction: toRef(props, 'direction'),
        stacked: toRef(props, 'stacked'),
        fixed: toRef(props, 'fixedTabs'),
        inset: toRef(props, 'inset'),
        sliderColor: toRef(props, 'sliderColor'),
        sliderTransition: toRef(props, 'sliderTransition'),
        sliderTransitionDuration: toRef(props, 'sliderTransitionDuration'),
        hideSlider: toRef(props, 'hideSlider')
      }
    });
    useRender(() => {
      const slideGroupProps = VSlideGroup.filterProps(props);
      const hasWindow = !!(slots.window || props.items.length > 0);
      return _createElementVNode$1(_Fragment$1, null, [_createVNode$1(VSlideGroup, _mergeProps$1(slideGroupProps, {
        "modelValue": model.value,
        "onUpdate:modelValue": $event => model.value = $event,
        "class": ['v-tabs', `v-tabs--${props.direction}`, `v-tabs--align-tabs-${props.alignTabs}`, {
          'v-tabs--fixed-tabs': props.fixedTabs,
          'v-tabs--grow': props.grow,
          'v-tabs--inset': props.inset,
          'v-tabs--stacked': props.stacked
        }, densityClasses.value, backgroundColorClasses.value, props.class],
        "style": [{
          '--v-tabs-height': convertToUnit(props.height),
          '--v-tabs-inset-padding': props.inset ? convertToUnit(props.insetPadding) : undefined,
          '--v-tabs-inset-radius': props.inset ? convertToUnit(props.insetRadius) : undefined
        }, backgroundColorStyles.value, props.style],
        "role": "tablist",
        "symbol": VTabsSymbol
      }, scopeId, attrs), {
        default: slots.default ?? (() => items.value.map(item => slots.tab?.({
          item
        }) ?? _createVNode$1(VTab, _mergeProps$1(item, {
          "key": item.text,
          "value": item.value,
          "spaced": props.spaced
        }), {
          default: slots[`tab.${item.value}`] ? () => slots[`tab.${item.value}`]?.({
            item
          }) : undefined
        }))),
        prev: slots.prev,
        next: slots.next
      }), hasWindow && _createVNode$1(VTabsWindow, _mergeProps$1({
        "modelValue": model.value,
        "onUpdate:modelValue": $event => model.value = $event,
        "key": "tabs-window"
      }, scopeId), {
        default: () => [items.value.map(item => slots.item?.({
          item
        }) ?? _createVNode$1(VTabsWindowItem, {
          "value": item.value
        }, {
          default: () => slots[`item.${item.value}`]?.({
            item
          })
        })), slots.window?.()]
      })]);
    });
    return {};
  }
});

const {createElementVNode:_createElementVNode,toDisplayString:_toDisplayString,createTextVNode:_createTextVNode,Fragment:_Fragment,openBlock:_openBlock$1,createElementBlock:_createElementBlock,createCommentVNode:_createCommentVNode,unref:_unref,withCtx:_withCtx,createVNode:_createVNode,createBlock:_createBlock$1,renderList:_renderList,normalizeClass:_normalizeClass,mergeProps:_mergeProps,withKeys:_withKeys} = await importShared('vue');


const _hoisted_1 = { class: "transfer-history-desktop-toolbar ra-toolbar" };
const _hoisted_2 = { class: "min-w-0 flex-1" };
const _hoisted_3 = { class: "ra-count-line" };
const _hoisted_4 = {
  key: 0,
  class: "ra-run-note"
};
const _hoisted_5 = { class: "transfer-history-desktop-tools ra-tools" };
const _hoisted_6 = {
  class: "ra-filter-row",
  role: "group",
  "aria-label": "按刮削状态筛选"
};
const _hoisted_7 = { class: "ra-filter-hint" };
const _hoisted_8 = { class: "font-weight-medium" };
const _hoisted_9 = { class: "ra-loading" };
const _hoisted_10 = {
  key: 5,
  class: "ra-empty transfer-history-desktop-empty"
};
const _hoisted_11 = { class: "ra-empty-title" };
const _hoisted_12 = { class: "ra-empty-text" };
const _hoisted_13 = ["title"];
const _hoisted_14 = { class: "transfer-history-desktop-media-cell" };
const _hoisted_15 = {
  class: "transfer-history-desktop-poster-frame rounded-md",
  "aria-hidden": "true"
};
const _hoisted_16 = { class: "transfer-history-desktop-poster-placeholder ra-poster-placeholder" };
const _hoisted_17 = { class: "transfer-history-desktop-record__identity" };
const _hoisted_18 = ["title"];
const _hoisted_19 = ["title"];
const _hoisted_20 = { class: "transfer-history-desktop-record__paths" };
const _hoisted_21 = ["title"];
const _hoisted_22 = { class: "transfer-history-path-storage" };
const _hoisted_23 = { class: "transfer-history-desktop-record__path-text ra-path-text" };
const _hoisted_24 = ["title"];
const _hoisted_25 = { class: "transfer-history-path-storage" };
const _hoisted_26 = { class: "transfer-history-desktop-record__path-text ra-path-text" };
const _hoisted_27 = { class: "transfer-history-desktop-record__facts" };
const _hoisted_28 = { class: "transfer-history-desktop-record__status" };
const _hoisted_29 = { class: "transfer-history-desktop-record__metadata num" };
const _hoisted_30 = { key: 1 };
const _hoisted_31 = ["datetime", "title"];
const _hoisted_32 = {
  key: 7,
  class: "ra-pagination"
};
const _hoisted_33 = { class: "ra-pagination-summary" };
const _hoisted_34 = { class: "d-flex flex-wrap ga-2 align-start" };
const _hoisted_35 = {
  key: 0,
  class: "text-center py-6"
};
const _hoisted_36 = { key: 0 };
const _hoisted_37 = { key: 1 };
const _hoisted_38 = {
  key: 2,
  class: "text-center text-medium-emphasis py-8"
};
const _hoisted_39 = { class: "text-body-2 mt-2" };

const {computed,nextTick,onBeforeUnmount,onMounted,reactive,ref,watch} = await importShared('vue');


const _sfc_main$1 = {
  __name: 'ScrapeDashboard',
  props: {
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: 'RaccoonAdult' },
  compact: { type: Boolean, default: false },
},
  setup(__props) {

const props = __props;

const base = computed(() => `plugin/${props.pluginId || 'RaccoonAdult'}`);
const status = ref(null);
const loading = ref(true);
const loadError = ref('');
const action = ref('');
const filter = ref('all');
const keyword = ref('');
const page = ref(1);
const pageSize = ref(20);
const pageSizes = [20, 50, 100, 150, 200];
const toast = reactive({ show: false, text: '', color: 'success' });

const matchOpen = ref(false);
const matchTarget = ref(null);
const matchTab = ref('code');
const matchCode = ref('');
const matchQuery = ref('');
const candidates = ref([]);
const searching = ref(false);
const searchAttempted = ref(false);
const searchHint = ref('');
// 按番号与候选搜索是两个独立表单，错误只能显示在产生它的页签里。
const codeError = ref('');
const searchError = ref('');
const activeMatchError = computed(() => matchTab.value === 'search' ? searchError.value : codeError.value);
const matchSubmitting = ref(false);
let searchSeq = 0;
let submitSeq = 0;

const STATUS = {
  done: { label: '成功', color: 'success', icon: 'mdi-check-circle-outline' },
  failed: { label: '失败', color: 'error', icon: 'mdi-alert-circle-outline' },
  pending: { label: '待处理', color: 'info', icon: 'mdi-clock-outline' },
  unsupported: { label: '无法识别', color: 'warning', icon: 'mdi-help-circle-outline' },
};
const FILTERS = [
  { value: 'all', label: '全部', icon: 'mdi-view-list-outline' },
  { value: 'done', label: '成功', icon: 'mdi-check-circle-outline' },
  { value: 'failed', label: '失败', icon: 'mdi-alert-circle-outline' },
  { value: 'pending', label: '待处理', icon: 'mdi-clock-outline' },
  { value: 'unsupported', label: '无法识别', icon: 'mdi-help-circle-outline' },
];

function unwrap(response) {
  if (response && response.success !== undefined && response.data !== undefined) return response.data
  return response?.data ?? response
}
function errorText(e) {
  const d = e?.response?.data || {};
  return typeof (d.detail || d.message) === 'string' ? (d.detail || d.message) : (e?.message || '请求失败')
}
function statusInfo(item) {
  return STATUS[item?.status] || { label: item?.status || '未知', color: 'grey', icon: 'mdi-help-circle-outline' }
}
function notify(text, color = 'success') {
  toast.text = text;
  toast.color = color;
  toast.show = true;
}
function formatTime(ts) {
  const n = Number(ts);
  if (!Number.isFinite(n) || n <= 0) return '—'
  const date = new Date(n * 1000);
  const diff = Math.max(0, Date.now() - date.getTime());
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} 小时前`
  const days = Math.floor(hours / 24);
  if (days === 1) return '昨天'
  if (days < 7) return `${days} 天前`
  return date.toLocaleDateString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })
}
function fullTime(ts) {
  const n = Number(ts);
  if (!Number.isFinite(n) || n <= 0) return ''
  return new Date(n * 1000).toLocaleString('zh-CN', { hour12: false })
}

const items = computed(() => Array.isArray(status.value?.items) ? status.value.items : []);
const bindings = computed(() => Array.isArray(status.value?.bindings) ? status.value.bindings : []);
const counts = computed(() => status.value?.counts || {});
const running = computed(() => Boolean(status.value?.running));
const enabled = computed(() => Boolean(status.value?.enabled));
const problems = computed(() => Array.isArray(status.value?.problems) ? status.value.problems : []);
const intervalText = computed(() => {
  const n = Number(status.value?.scan_interval || 5);
  if (n >= 60 && n % 60 === 0) return `${n / 60} 分钟`
  return `${n} 秒`
});
const filtered = computed(() => {
  const q = keyword.value.trim().toLowerCase();
  return items.value.filter(item => {
    if (filter.value !== 'all' && item.status !== filter.value) return false
    if (!q) return true
    return [item.name, item.code, item.title, item.binding_name, item.reason]
      .some(value => String(value || '').toLowerCase().includes(q))
  })
});
const pageCount = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize.value)));
const paged = computed(() => {
  const start = (page.value - 1) * pageSize.value;
  return filtered.value.slice(start, start + pageSize.value)
});
const rangeText = computed(() => {
  if (!filtered.value.length) return '共 0 条记录'
  const start = (page.value - 1) * pageSize.value + 1;
  const end = Math.min(page.value * pageSize.value, filtered.value.length);
  return `显示 ${start}–${end} / 共 ${filtered.value.length} 条`
});
const lastRunText = computed(() => {
  const run = status.value?.last_run || {};
  if (!run.finished_at) return '尚无巡检记录'
  return `上次巡检 ${formatTime(run.finished_at)}：扫描 ${run.scanned || 0} 条，处理 ${run.processed || 0} 条，`
    + `成功 ${run.done || 0}，失败 ${run.failed || 0}`
});

watch([filtered, pageSize], () => {
  if (page.value > pageCount.value) page.value = pageCount.value;
  if (page.value < 1) page.value = 1;
});

function filterCount(value) {
  return value === 'all' ? items.value.length : Number(counts.value[value] || 0)
}
function onFilter(value) {
  filter.value = value;
  page.value = 1;
}
function bindingFor(item) {
  return bindings.value.find(row => row.id === item?.binding_id) || null
}
function displayTitle(item) {
  return item?.title || item?.name || '未命名种子'
}
function subtitle(item) {
  const bits = [item?.code || '待识别'];
  if (item?.binding_name) bits.push(item.binding_name);
  if (item?.attempts) bits.push(`第 ${item.attempts} 次`);
  return bits.join(' · ')
}
function sourcePath(item) {
  const root = String(bindingFor(item)?.download_root || '').replace(/\/+$/, '');
  if (root && item?.name) return `${root}/${item.name}`
  return item?.name || item?.key || ''
}
function hasError(item) {
  return ['failed', 'unsupported'].includes(item?.status)
}
function destinationText(item) {
  const row = bindingFor(item);
  if (hasError(item)) {
    const stage = item?.stage ? `${item.stage}：` : '';
    return `${stage}${item?.reason || '处理失败'}`
  }
  if (item?.lib_dir) return item.lib_dir
  if (row?.library_root) return row.library_root
  return item?.status === 'pending' ? '等待处理' : '媒体库路径'
}
function isRetryable(item) {
  return ['failed', 'unsupported'].includes(item?.status)
}

async function load(silent = false) {
  if (!silent) loading.value = true;
  try {
    const data = unwrap(await props.api.get(`${base.value}/status`));
    if (!data || typeof data !== 'object') throw new Error('后端未返回状态')
    status.value = data;
    loadError.value = '';
  } catch (e) {
    loadError.value = '读取刮削状态失败：' + errorText(e);
  } finally {
    if (!silent) loading.value = false;
  }
}
async function post(path, payload = {}) {
  return unwrap(await props.api.post(`${base.value}${path}`, payload))
}
async function runNow() {
  if (action.value) return
  action.value = 'run';
  try {
    const res = await post('/run', { limit: status.value?.run_limit });
    if (res?.started) notify(res.message || '已开始巡检');
    else notify(res?.message || '无法开始巡检', 'error');
    await load(true);
  } catch (e) {
    notify('开始巡检失败：' + errorText(e), 'error');
  } finally {
    action.value = '';
  }
}
async function stopNow() {
  if (action.value) return
  action.value = 'stop';
  try {
    const res = await post('/stop');
    notify(res?.message || '已请求停止');
    setTimeout(() => load(true), 600);
  } catch (e) {
    notify('停止失败：' + errorText(e), 'error');
  } finally {
    action.value = '';
  }
}
async function retryRow(item) {
  if (!item || !isRetryable(item) || action.value) return
  action.value = 'retry';
  try {
    const res = await post('/retry', { keys: [item.key] });
    notify(res?.started ? (res.message || '已加入重试') : (res?.message || '重试请求已提交'),
      res?.started ? 'success' : 'warning');
    await load(true);
  } catch (e) {
    notify('重试失败：' + errorText(e), 'error');
  } finally {
    action.value = '';
  }
}

function openMatch(item, tab) {
  if (!item) return
  // 让上一次弹窗里仍在途的请求失效，避免迟到错误串到新表单。
  searchSeq += 1;
  submitSeq += 1;
  matchTarget.value = item;
  matchTab.value = tab;
  matchCode.value = item.code || '';
  matchQuery.value = item.code || item.name || '';
  candidates.value = [];
  searchAttempted.value = false;
  searchHint.value = '';
  codeError.value = '';
  searchError.value = '';
  searching.value = false;
  matchOpen.value = true;
  if (tab === 'search') nextTick(() => runSearch());
}
function onMatchTabChange(tab) {
  if (tab === 'search' && matchOpen.value && !searching.value && !searchAttempted.value) {
    nextTick(() => runSearch());
  }
}
async function runSearch() {
  const seq = ++searchSeq;
  const q = matchQuery.value.trim();
  searchError.value = '';
  searchHint.value = '';
  if (q.length < 2) {
    searchError.value = '请至少输入 2 个字符的番号或标题';
    candidates.value = [];
    searching.value = false;
    return
  }
  searching.value = true;
  try {
    const res = unwrap(await props.api.post(`${base.value}/search`, { query: q }));
    if (seq !== searchSeq || !matchOpen.value) return
    candidates.value = Array.isArray(res?.items) ? res.items : [];
    searchAttempted.value = true;
    if (!res?.success) {
      searchError.value = res?.message || '搜索失败';
      candidates.value = [];
    } else if (!candidates.value.length) {
      searchHint.value = res.message || '没有找到候选结果，可更换关键词或改用番号重试';
    }
  } catch (e) {
    if (seq !== searchSeq || !matchOpen.value) return
    searchError.value = '搜索失败：' + errorText(e);
    candidates.value = [];
  } finally {
    if (seq === searchSeq) searching.value = false;
  }
}
async function submitMatch(extra) {
  if (matchSubmitting.value || !matchTarget.value) return
  const tab = matchTab.value === 'search' ? 'search' : 'code';
  const seq = ++submitSeq;
  const fail = message => {
    if (tab === 'search') searchError.value = message;
    else codeError.value = message;
  };
  matchSubmitting.value = true;
  if (tab === 'search') searchError.value = '';
  else codeError.value = '';
  try {
    const payload = { key: matchTarget.value.key, ...extra };
    const res = unwrap(await post('/manual_match', payload));
    if (seq !== submitSeq || !matchOpen.value) return
    if (!res?.started) {
      fail(res?.message || '无法开始这次匹配');
      return
    }
    matchOpen.value = false;
    notify(res.message || '已提交手动匹配');
    setTimeout(() => load(true), 500);
    setTimeout(() => load(true), 1800);
  } catch (e) {
    if (seq === submitSeq && matchOpen.value) fail('提交失败：' + errorText(e));
  } finally {
    if (seq === submitSeq) matchSubmitting.value = false;
  }
}
function submitCode() {
  const code = matchCode.value.trim();
  if (!code) {
    codeError.value = '请输入要重新匹配的番号';
    return
  }
  return submitMatch({ code })
}
function chooseCandidate(candidate) {
  const code = String(candidate.number || candidate.movie_id || '').trim();
  if (!code) {
    searchError.value = '该候选没有可用于入库的番号';
    return
  }
  return submitMatch({ code, provider: candidate.provider, movie_id: candidate.movie_id })
}

let pollTimer = null;
onMounted(() => {
  load();
  pollTimer = setInterval(() => {
    if (!document.hidden && !matchOpen.value) load(true);
  }, 3000);
});
onBeforeUnmount(() => {
  if (pollTimer) clearInterval(pollTimer);
});

return (_ctx, _cache) => {
  return (_openBlock$1(), _createElementBlock("section", {
    class: _normalizeClass(["ra-page transfer-history-desktop-page", { 'ra-page--compact': __props.compact }])
  }, [
    _createElementVNode("header", _hoisted_1, [
      _createElementVNode("div", _hoisted_2, [
        _cache[15] || (_cache[15] = _createElementVNode("h2", { class: "ms-1 truncate text-2xl font-bold leading-7 text-high-emphasis sm:overflow-visible sm:text-3xl sm:leading-9 md:mb-0" }, [
          _createElementVNode("span", { class: "text-moviepilot" }, "浣熊刮削")
        ], -1)),
        _createElementVNode("div", _hoisted_3, [
          _createVNode(_unref(VChip), {
            size: "small",
            variant: "tonal",
            class: "ra-count-chip",
            title: lastRunText.value
          }, {
            default: _withCtx(() => [
              _createTextVNode(" 共 " + _toDisplayString(items.value.length) + " 条记录", 1),
              (status.value)
                ? (_openBlock$1(), _createElementBlock(_Fragment, { key: 0 }, [
                    _createTextVNode(" · 成功 " + _toDisplayString(Number(counts.value.done || 0)) + " · 失败 " + _toDisplayString(Number(counts.value.failed || 0) + Number(counts.value.unsupported || 0)), 1)
                  ], 64))
                : _createCommentVNode("", true)
            ]),
            _: 1
          }, 8, ["title"]),
          (status.value)
            ? (_openBlock$1(), _createElementBlock("span", _hoisted_4, "MetaTube 自动巡检 · 每 " + _toDisplayString(intervalText.value) + "一次 · 每轮最多 " + _toDisplayString(status.value.run_limit || 5) + " 条", 1))
            : _createCommentVNode("", true)
        ])
      ]),
      _createElementVNode("div", _hoisted_5, [
        _createVNode(_unref(VTextField), {
          modelValue: keyword.value,
          "onUpdate:modelValue": _cache[0] || (_cache[0] = $event => ((keyword).value = $event)),
          class: "transfer-history-desktop-search ra-search",
          placeholder: "搜索番号、标题或种子",
          variant: "solo",
          flat: "",
          rounded: "pill",
          density: "compact",
          "hide-details": "",
          clearable: "",
          "prepend-inner-icon": "mdi-magnify",
          "aria-label": "搜索刮削记录"
        }, null, 8, ["modelValue"]),
        (running.value)
          ? (_openBlock$1(), _createBlock$1(_unref(VBtn), {
              key: 0,
              icon: "mdi-stop",
              variant: "tonal",
              color: "error",
              loading: action.value === 'stop',
              disabled: Boolean(action.value) && action.value !== 'stop',
              title: "停止当前巡检",
              "aria-label": "停止当前巡检",
              onClick: stopNow
            }, null, 8, ["loading", "disabled"]))
          : _createCommentVNode("", true),
        _createVNode(_unref(VBtn), {
          icon: "mdi-play",
          variant: "tonal",
          color: "primary",
          loading: action.value === 'run',
          disabled: running.value || !enabled.value || Boolean(action.value),
          title: "立即巡检一次",
          "aria-label": "立即巡检一次",
          onClick: runNow
        }, null, 8, ["loading", "disabled"]),
        _createVNode(_unref(VBtn), {
          icon: "mdi-refresh",
          variant: "tonal",
          loading: loading.value && Boolean(status.value),
          disabled: Boolean(action.value),
          title: "刷新刮削记录",
          "aria-label": "刷新刮削记录",
          onClick: _cache[1] || (_cache[1] = $event => (load()))
        }, null, 8, ["loading", "disabled"])
      ])
    ]),
    _createElementVNode("div", _hoisted_6, [
      (_openBlock$1(), _createElementBlock(_Fragment, null, _renderList(FILTERS, (f) => {
        return _createVNode(_unref(VChip), {
          key: f.value,
          color: filter.value === f.value ? (f.value === 'all' ? 'primary' : STATUS[f.value]?.color) : undefined,
          variant: filter.value === f.value ? 'flat' : 'tonal',
          "prepend-icon": f.icon,
          size: "small",
          onClick: $event => (onFilter(f.value))
        }, {
          default: _withCtx(() => [
            _createTextVNode(_toDisplayString(f.label) + " " + _toDisplayString(filterCount(f.value)), 1)
          ]),
          _: 2
        }, 1032, ["color", "variant", "prepend-icon", "onClick"])
      }), 64)),
      _createElementVNode("span", _hoisted_7, _toDisplayString(running.value ? '正在巡检，记录会自动刷新…' : lastRunText.value), 1)
    ]),
    (running.value)
      ? (_openBlock$1(), _createBlock$1(_unref(VProgressLinear), {
          key: 0,
          indeterminate: "",
          color: "primary",
          rounded: ""
        }))
      : _createCommentVNode("", true),
    (loadError.value)
      ? (_openBlock$1(), _createBlock$1(_unref(VAlert), {
          key: 1,
          type: "error",
          variant: "tonal",
          density: "compact",
          closable: "",
          "onClick:close": _cache[2] || (_cache[2] = $event => (loadError.value = ''))
        }, {
          default: _withCtx(() => [
            _createTextVNode(_toDisplayString(loadError.value), 1)
          ]),
          _: 1
        }))
      : _createCommentVNode("", true),
    (status.value && !enabled.value)
      ? (_openBlock$1(), _createBlock$1(_unref(VAlert), {
          key: 2,
          type: "warning",
          variant: "tonal",
          density: "compact"
        }, {
          default: _withCtx(() => [...(_cache[16] || (_cache[16] = [
            _createTextVNode(" 插件尚未启用。请到卡片右上角「更多 → 设置」中启用并保存，自动巡检才会开始。 ", -1)
          ]))]),
          _: 1
        }))
      : (status.value && problems.value.length)
        ? (_openBlock$1(), _createBlock$1(_unref(VAlert), {
            key: 3,
            type: "warning",
            variant: "tonal",
            density: "compact"
          }, {
            default: _withCtx(() => [
              _createElementVNode("div", _hoisted_8, "当前配置有 " + _toDisplayString(problems.value.length) + " 项需要处理", 1),
              (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(problems.value, (p, i) => {
                return (_openBlock$1(), _createElementBlock("div", {
                  key: i,
                  class: "text-caption"
                }, _toDisplayString(p), 1))
              }), 128))
            ]),
            _: 1
          }))
        : _createCommentVNode("", true),
    (!status.value && loading.value)
      ? (_openBlock$1(), _createBlock$1(_unref(VTable), {
          key: 4,
          class: "ra-history-table ra-history-table--loading"
        }, {
          default: _withCtx(() => [
            _createElementVNode("div", _hoisted_9, [
              _createVNode(_unref(VProgressCircular), {
                indeterminate: "",
                color: "primary",
                size: "34"
              }),
              _cache[17] || (_cache[17] = _createElementVNode("span", null, "正在读取刮削记录…", -1))
            ])
          ]),
          _: 1
        }))
      : (!filtered.value.length)
        ? (_openBlock$1(), _createElementBlock("div", _hoisted_10, [
            _createVNode(_unref(VIcon), {
              size: "48",
              icon: "mdi-movie-open-outline"
            }),
            _createElementVNode("div", _hoisted_11, _toDisplayString(items.value.length ? '没有符合筛选条件的记录' : '还没有刮削记录'), 1),
            _createElementVNode("div", _hoisted_12, _toDisplayString(items.value.length ? '换一个状态或关键词试试。' : '自动巡检开始后，扫描过的种子、成功与失败结果都会显示在这里。'), 1),
            (items.value.length)
              ? (_openBlock$1(), _createBlock$1(_unref(VBtn), {
                  key: 0,
                  variant: "tonal",
                  size: "small",
                  onClick: _cache[3] || (_cache[3] = $event => {keyword.value = ''; onFilter('all');})
                }, {
                  default: _withCtx(() => [...(_cache[18] || (_cache[18] = [
                    _createTextVNode("清除筛选", -1)
                  ]))]),
                  _: 1
                }))
              : _createCommentVNode("", true)
          ]))
        : (_openBlock$1(), _createBlock$1(_unref(VTable), {
            key: 6,
            class: "ra-history-table transfer-history-desktop-virtual"
          }, {
            default: _withCtx(() => [
              _createElementVNode("tbody", null, [
                (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(paged.value, (item) => {
                  return (_openBlock$1(), _createElementBlock("tr", {
                    key: item.key,
                    class: "transfer-history-desktop-record-row"
                  }, [
                    _createElementVNode("td", null, [
                      _createElementVNode("article", {
                        class: _normalizeClass(["transfer-history-desktop-record ra-record", `ra-record--${item.status || 'pending'}`])
                      }, [
                        _createElementVNode("div", {
                          class: "ra-row-state",
                          title: statusInfo(item).label
                        }, [
                          _createVNode(_unref(VIcon), {
                            icon: statusInfo(item).icon,
                            color: statusInfo(item).color,
                            size: "20"
                          }, null, 8, ["icon", "color"])
                        ], 8, _hoisted_13),
                        _createElementVNode("div", _hoisted_14, [
                          _createElementVNode("div", _hoisted_15, [
                            _createElementVNode("div", _hoisted_16, [
                              _createVNode(_unref(VIcon), {
                                icon: "mdi-filmstrip-box-multiple",
                                size: "22"
                              })
                            ])
                          ]),
                          _createElementVNode("div", _hoisted_17, [
                            _createElementVNode("strong", {
                              title: displayTitle(item)
                            }, _toDisplayString(displayTitle(item)), 9, _hoisted_18),
                            _createElementVNode("small", {
                              title: subtitle(item)
                            }, _toDisplayString(subtitle(item)), 9, _hoisted_19)
                          ])
                        ]),
                        _createElementVNode("div", _hoisted_20, [
                          _createElementVNode("div", {
                            class: _normalizeClass(["transfer-history-desktop-record__path transfer-history-path--source", { 'transfer-history-path--linked': item.status === 'done' }]),
                            title: sourcePath(item)
                          }, [
                            _cache[19] || (_cache[19] = _createElementVNode("span", {
                              class: "transfer-history-path-node",
                              "aria-hidden": "true"
                            }, null, -1)),
                            _createElementVNode("span", _hoisted_22, _toDisplayString(item.binding_name || '下载'), 1),
                            _createElementVNode("span", _hoisted_23, _toDisplayString(sourcePath(item)), 1)
                          ], 10, _hoisted_21),
                          _createElementVNode("div", {
                            class: _normalizeClass(["transfer-history-desktop-record__path", hasError(item) ? 'ra-path-error' : 'transfer-history-path--destination']),
                            title: destinationText(item)
                          }, [
                            _cache[20] || (_cache[20] = _createElementVNode("span", {
                              class: "transfer-history-path-node",
                              "aria-hidden": "true"
                            }, null, -1)),
                            _createElementVNode("span", _hoisted_25, _toDisplayString(hasError(item) ? '原因' : '媒体库'), 1),
                            _createElementVNode("span", _hoisted_26, _toDisplayString(destinationText(item)), 1)
                          ], 10, _hoisted_24)
                        ]),
                        _createElementVNode("div", _hoisted_27, [
                          _createElementVNode("div", _hoisted_28, [
                            _createVNode(_unref(VChip), {
                              color: statusInfo(item).color,
                              size: "small",
                              variant: "tonal"
                            }, {
                              default: _withCtx(() => [
                                _createTextVNode(_toDisplayString(statusInfo(item).label), 1)
                              ]),
                              _: 2
                            }, 1032, ["color"]),
                            _createVNode(_unref(VMenu), { location: "bottom end" }, {
                              activator: _withCtx(({ props: menuProps }) => [
                                _createVNode(_unref(VBtn), _mergeProps({ ref_for: true }, menuProps, {
                                  size: "small",
                                  variant: "tonal",
                                  color: "primary",
                                  "prepend-icon": "mdi-auto-fix",
                                  disabled: Boolean(action.value),
                                  "aria-label": `${displayTitle(item)} 的匹配操作`
                                }), {
                                  default: _withCtx(() => [...(_cache[21] || (_cache[21] = [
                                    _createTextVNode("重新匹配", -1)
                                  ]))]),
                                  _: 1
                                }, 16, ["disabled", "aria-label"])
                              ]),
                              default: _withCtx(() => [
                                _createVNode(_unref(VList), {
                                  density: "compact",
                                  class: "ra-action-menu"
                                }, {
                                  default: _withCtx(() => [
                                    _createVNode(_unref(VListItem), {
                                      "prepend-icon": "mdi-barcode-scan",
                                      title: "按番号重新匹配",
                                      subtitle: "输入或修改标准番号，重新获取元数据与封面",
                                      onClick: $event => (openMatch(item, 'code'))
                                    }, null, 8, ["onClick"]),
                                    _createVNode(_unref(VListItem), {
                                      "prepend-icon": "mdi-movie-search-outline",
                                      title: "搜索后手动匹配",
                                      subtitle: "搜索 MetaTube，从候选中选择正确影片",
                                      onClick: $event => (openMatch(item, 'search'))
                                    }, null, 8, ["onClick"]),
                                    (isRetryable(item))
                                      ? (_openBlock$1(), _createElementBlock(_Fragment, { key: 0 }, [
                                          _createVNode(_unref(VDivider)),
                                          _createVNode(_unref(VListItem), {
                                            "prepend-icon": "mdi-refresh",
                                            "base-color": "warning",
                                            title: "重置失败状态并重试",
                                            subtitle: "清除失败标记，让自动巡检重新处理",
                                            onClick: $event => (retryRow(item))
                                          }, null, 8, ["onClick"])
                                        ], 64))
                                      : _createCommentVNode("", true)
                                  ]),
                                  _: 2
                                }, 1024)
                              ]),
                              _: 2
                            }, 1024)
                          ]),
                          _createElementVNode("div", _hoisted_29, [
                            (item.stage)
                              ? (_openBlock$1(), _createBlock$1(_unref(VChip), {
                                  key: 0,
                                  size: "x-small",
                                  variant: "tonal"
                                }, {
                                  default: _withCtx(() => [
                                    _createTextVNode(_toDisplayString(item.stage), 1)
                                  ]),
                                  _: 2
                                }, 1024))
                              : _createCommentVNode("", true),
                            (item.code)
                              ? (_openBlock$1(), _createElementBlock("span", _hoisted_30, _toDisplayString(item.code), 1))
                              : _createCommentVNode("", true),
                            _createElementVNode("time", {
                              datetime: fullTime(item.updated_at),
                              title: fullTime(item.updated_at)
                            }, _toDisplayString(formatTime(item.updated_at)), 9, _hoisted_31)
                          ])
                        ])
                      ], 2)
                    ])
                  ]))
                }), 128))
              ])
            ]),
            _: 1
          })),
    (status.value && filtered.value.length)
      ? (_openBlock$1(), _createElementBlock("footer", _hoisted_32, [
          _createVNode(_unref(VSelect), {
            modelValue: pageSize.value,
            "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => ((pageSize).value = $event)),
            items: pageSizes,
            class: "ra-page-size",
            variant: "solo",
            flat: "",
            rounded: "pill",
            density: "compact",
            "hide-details": "",
            "aria-label": "每页显示条数"
          }, null, 8, ["modelValue"]),
          _createElementVNode("span", _hoisted_33, _toDisplayString(rangeText.value), 1),
          _createVNode(_unref(VSpacer)),
          _createVNode(_unref(VPagination), {
            modelValue: page.value,
            "onUpdate:modelValue": _cache[5] || (_cache[5] = $event => ((page).value = $event)),
            length: pageCount.value,
            "total-visible": 5,
            density: "compact",
            color: "primary",
            size: "small"
          }, null, 8, ["modelValue", "length"])
        ]))
      : _createCommentVNode("", true),
    _createVNode(_unref(VDialog), {
      modelValue: matchOpen.value,
      "onUpdate:modelValue": _cache[13] || (_cache[13] = $event => ((matchOpen).value = $event)),
      "max-width": "720",
      scrollable: ""
    }, {
      default: _withCtx(() => [
        (matchTarget.value)
          ? (_openBlock$1(), _createBlock$1(_unref(VCard), {
              key: 0,
              rounded: "lg"
            }, {
              default: _withCtx(() => [
                _createVNode(_unref(VCardItem), null, {
                  prepend: _withCtx(() => [
                    _createVNode(_unref(VAvatar), {
                      color: "primary",
                      variant: "tonal",
                      rounded: "lg",
                      size: "44"
                    }, {
                      default: _withCtx(() => [
                        _createVNode(_unref(VIcon), {
                          icon: "mdi-movie-open-cog",
                          size: "26"
                        })
                      ]),
                      _: 1
                    })
                  ]),
                  default: _withCtx(() => [
                    _createVNode(_unref(VCardTitle), { class: "text-subtitle-1 font-weight-bold" }, {
                      default: _withCtx(() => [...(_cache[22] || (_cache[22] = [
                        _createTextVNode("重新匹配刮削结果", -1)
                      ]))]),
                      _: 1
                    }),
                    _createVNode(_unref(VCardSubtitle), { class: "text-truncate" }, {
                      default: _withCtx(() => [
                        _createTextVNode(_toDisplayString(matchTarget.value.name) + " · " + _toDisplayString(matchTarget.value.code || '待识别'), 1)
                      ]),
                      _: 1
                    })
                  ]),
                  _: 1
                }),
                _createVNode(_unref(VTabs), {
                  modelValue: matchTab.value,
                  "onUpdate:modelValue": [
                    _cache[6] || (_cache[6] = $event => ((matchTab).value = $event)),
                    onMatchTabChange
                  ],
                  color: "primary",
                  density: "comfortable"
                }, {
                  default: _withCtx(() => [
                    _createVNode(_unref(VTab), {
                      value: "code",
                      "prepend-icon": "mdi-barcode"
                    }, {
                      default: _withCtx(() => [...(_cache[23] || (_cache[23] = [
                        _createTextVNode("按番号重新匹配", -1)
                      ]))]),
                      _: 1
                    }),
                    _createVNode(_unref(VTab), {
                      value: "search",
                      "prepend-icon": "mdi-movie-search"
                    }, {
                      default: _withCtx(() => [...(_cache[24] || (_cache[24] = [
                        _createTextVNode("搜索候选影片", -1)
                      ]))]),
                      _: 1
                    })
                  ]),
                  _: 1
                }, 8, ["modelValue"]),
                _createVNode(_unref(VDivider)),
                _createVNode(_unref(VCardText), null, {
                  default: _withCtx(() => [
                    (activeMatchError.value)
                      ? (_openBlock$1(), _createBlock$1(_unref(VAlert), {
                          key: 0,
                          type: "error",
                          variant: "tonal",
                          density: "compact",
                          class: "mb-4"
                        }, {
                          default: _withCtx(() => [
                            _createTextVNode(_toDisplayString(activeMatchError.value), 1)
                          ]),
                          _: 1
                        }))
                      : _createCommentVNode("", true),
                    _createVNode(_unref(VWindow), {
                      modelValue: matchTab.value,
                      "onUpdate:modelValue": _cache[11] || (_cache[11] = $event => ((matchTab).value = $event))
                    }, {
                      default: _withCtx(() => [
                        _createVNode(_unref(VWindowItem), { value: "code" }, {
                          default: _withCtx(() => [
                            _createVNode(_unref(VTextField), {
                              modelValue: matchCode.value,
                              "onUpdate:modelValue": [
                                _cache[7] || (_cache[7] = $event => ((matchCode).value = $event)),
                                _cache[8] || (_cache[8] = $event => (codeError.value = ''))
                              ],
                              label: "标准番号",
                              variant: "outlined",
                              "prepend-inner-icon": "mdi-barcode",
                              placeholder: "例如 ABC-123 或 FC2-PPV-1234567",
                              hint: "按番号在 MetaTube 中重新获取标题、演员、标签、NFO 和封面",
                              "persistent-hint": "",
                              autofocus: "",
                              onKeyup: _withKeys(submitCode, ["enter"])
                            }, null, 8, ["modelValue"])
                          ]),
                          _: 1
                        }),
                        _createVNode(_unref(VWindowItem), { value: "search" }, {
                          default: _withCtx(() => [
                            _createElementVNode("div", _hoisted_34, [
                              _createVNode(_unref(VTextField), {
                                modelValue: matchQuery.value,
                                "onUpdate:modelValue": [
                                  _cache[9] || (_cache[9] = $event => ((matchQuery).value = $event)),
                                  _cache[10] || (_cache[10] = $event => (searchError.value = ''))
                                ],
                                class: "flex-grow-1",
                                label: "搜索番号或标题",
                                variant: "outlined",
                                "prepend-inner-icon": "mdi-magnify",
                                "hide-details": "",
                                onKeyup: _withKeys(runSearch, ["enter"])
                              }, null, 8, ["modelValue"]),
                              _createVNode(_unref(VBtn), {
                                color: "primary",
                                variant: "tonal",
                                height: "56",
                                loading: searching.value,
                                "prepend-icon": "mdi-magnify",
                                onClick: runSearch
                              }, {
                                default: _withCtx(() => [...(_cache[25] || (_cache[25] = [
                                  _createTextVNode("搜索", -1)
                                ]))]),
                                _: 1
                              }, 8, ["loading"])
                            ]),
                            _cache[28] || (_cache[28] = _createElementVNode("div", { class: "text-caption text-medium-emphasis mt-2 mb-3" }, "先搜索 MetaTube 候选，再选择一条作为这个种子的刮削结果。", -1)),
                            (searching.value)
                              ? (_openBlock$1(), _createElementBlock("div", _hoisted_35, [
                                  _createVNode(_unref(VProgressCircular), {
                                    indeterminate: "",
                                    color: "primary",
                                    size: "32"
                                  }),
                                  _cache[26] || (_cache[26] = _createElementVNode("div", { class: "text-caption mt-2" }, "正在搜索 MetaTube…", -1))
                                ]))
                              : (candidates.value.length)
                                ? (_openBlock$1(), _createBlock$1(_unref(VList), {
                                    key: 1,
                                    variant: "tonal",
                                    density: "compact",
                                    rounded: "lg",
                                    borders: "",
                                    class: "ra-candidates"
                                  }, {
                                    default: _withCtx(() => [
                                      (_openBlock$1(true), _createElementBlock(_Fragment, null, _renderList(candidates.value, (c) => {
                                        return (_openBlock$1(), _createBlock$1(_unref(VListItem), {
                                          key: `${c.provider}:${c.movie_id}`
                                        }, {
                                          prepend: _withCtx(() => [
                                            _createVNode(_unref(VAvatar), {
                                              color: "primary",
                                              variant: "tonal",
                                              rounded: "lg",
                                              size: "38"
                                            }, {
                                              default: _withCtx(() => [
                                                _createVNode(_unref(VIcon), { icon: "mdi-filmstrip" })
                                              ]),
                                              _: 1
                                            })
                                          ]),
                                          append: _withCtx(() => [
                                            _createVNode(_unref(VBtn), {
                                              size: "small",
                                              color: "primary",
                                              variant: "tonal",
                                              loading: matchSubmitting.value,
                                              onClick: $event => (chooseCandidate(c))
                                            }, {
                                              default: _withCtx(() => [...(_cache[27] || (_cache[27] = [
                                                _createTextVNode("用此结果", -1)
                                              ]))]),
                                              _: 1
                                            }, 8, ["loading", "onClick"])
                                          ]),
                                          default: _withCtx(() => [
                                            _createVNode(_unref(VListItemTitle), { class: "font-weight-medium" }, {
                                              default: _withCtx(() => [
                                                _createTextVNode(_toDisplayString(c.number || c.movie_id) + " · " + _toDisplayString(c.title), 1)
                                              ]),
                                              _: 2
                                            }, 1024),
                                            _createVNode(_unref(VListItemSubtitle), null, {
                                              default: _withCtx(() => [
                                                _createTextVNode(_toDisplayString(c.provider), 1),
                                                (c.date)
                                                  ? (_openBlock$1(), _createElementBlock("span", _hoisted_36, " · " + _toDisplayString(c.date), 1))
                                                  : _createCommentVNode("", true),
                                                (c.actors?.length)
                                                  ? (_openBlock$1(), _createElementBlock("span", _hoisted_37, " · " + _toDisplayString(c.actors.slice(0, 4).join('、')), 1))
                                                  : _createCommentVNode("", true)
                                              ]),
                                              _: 2
                                            }, 1024)
                                          ]),
                                          _: 2
                                        }, 1024))
                                      }), 128))
                                    ]),
                                    _: 1
                                  }))
                                : (searchAttempted.value)
                                  ? (_openBlock$1(), _createElementBlock("div", _hoisted_38, [
                                      _createVNode(_unref(VIcon), {
                                        size: "40",
                                        color: "grey-lighten-1",
                                        icon: "mdi-movie-off-outline"
                                      }),
                                      _createElementVNode("div", _hoisted_39, _toDisplayString(searchHint.value || '没有找到候选结果'), 1)
                                    ]))
                                  : _createCommentVNode("", true)
                          ]),
                          _: 1
                        })
                      ]),
                      _: 1
                    }, 8, ["modelValue"])
                  ]),
                  _: 1
                }),
                _createVNode(_unref(VCardActions), { class: "pa-4 pt-0" }, {
                  default: _withCtx(() => [
                    _cache[31] || (_cache[31] = _createElementVNode("span", { class: "text-caption text-medium-emphasis" }, "成功后只更新该条目的媒体库结果", -1)),
                    _createVNode(_unref(VSpacer)),
                    _createVNode(_unref(VBtn), {
                      variant: "text",
                      disabled: matchSubmitting.value,
                      onClick: _cache[12] || (_cache[12] = $event => (matchOpen.value = false))
                    }, {
                      default: _withCtx(() => [...(_cache[29] || (_cache[29] = [
                        _createTextVNode("取消", -1)
                      ]))]),
                      _: 1
                    }, 8, ["disabled"]),
                    (matchTab.value === 'code')
                      ? (_openBlock$1(), _createBlock$1(_unref(VBtn), {
                          key: 0,
                          color: "primary",
                          "prepend-icon": "mdi-sync",
                          loading: matchSubmitting.value,
                          onClick: submitCode
                        }, {
                          default: _withCtx(() => [...(_cache[30] || (_cache[30] = [
                            _createTextVNode("开始重新匹配", -1)
                          ]))]),
                          _: 1
                        }, 8, ["loading"]))
                      : _createCommentVNode("", true)
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }))
          : _createCommentVNode("", true)
      ]),
      _: 1
    }, 8, ["modelValue"]),
    _createVNode(_unref(VSnackbar), {
      modelValue: toast.show,
      "onUpdate:modelValue": _cache[14] || (_cache[14] = $event => ((toast.show) = $event)),
      color: toast.color,
      timeout: 3200,
      location: "bottom"
    }, {
      default: _withCtx(() => [
        _createTextVNode(_toDisplayString(toast.text), 1)
      ]),
      _: 1
    }, 8, ["modelValue", "color"])
  ], 2))
}
}

};
const ScrapeDashboard = /*#__PURE__*/_export_sfc(_sfc_main$1, [['__scopeId',"data-v-de783020"]]);

const {openBlock:_openBlock,createBlock:_createBlock} = await importShared('vue');


const _sfc_main = {
  __name: 'AppPage',
  props: {
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
},
  setup(__props) {

// 左侧「浣熊刮削」入口：整页刮削记录、成功/失败状态与重新匹配。


return (_ctx, _cache) => {
  return (_openBlock(), _createBlock(ScrapeDashboard, {
    api: __props.api,
    "plugin-id": __props.pluginId || __props.sourcePluginId || 'RaccoonAdult'
  }, null, 8, ["api", "plugin-id"]))
}
}

};

export { _sfc_main as default };

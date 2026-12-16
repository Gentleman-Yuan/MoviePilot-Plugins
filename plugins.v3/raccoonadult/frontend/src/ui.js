// Vuetify is bundled into the plugin instead of assuming the host has already
// registered these controls globally.  Vuetify's injection keys use Symbol.for,
// so the components still pick up MoviePilot's active theme (dark / glass).
import 'vuetify/styles'

export {
  VAlert, VApp, VAvatar, VBtn, VCard, VCardActions, VCardItem, VCardSubtitle,
  VCardText, VCardTitle, VChip, VCol, VContainer, VDialog, VDivider, VIcon,
  VList, VListItem, VListItemSubtitle, VListItemTitle, VMenu, VPagination,
  VProgressCircular, VProgressLinear, VRow, VSelect, VSheet, VSkeletonLoader, VSnackbar, VSpacer,
  VSwitch, VTab, VTable, VTabs, VTextarea, VTextField, VThemeProvider, VWindow,
  VWindowItem,
} from 'vuetify/components'

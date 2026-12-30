pragma Singleton
import QtQuick

QtObject {
  property bool dark: Application.styleHints.colorScheme === Qt.ColorScheme.Dark

  readonly property color window: dark ? "#1b1d21" : "#f3f4f5"
  readonly property color pane: dark ? "#22252a" : "#ffffff"
  readonly property color text: dark ? "#e7e9ec" : "#1c1f23"
  readonly property color muted: dark ? "#a3a9b2" : "#59616b"
  readonly property color line: dark ? "#363a41" : "#d9dce0"
  readonly property color accent: dark ? "#e2b04a" : "#855700"
  readonly property color accentText: dark ? "#1b1d21" : "#ffffff"
  readonly property color danger: dark ? "#ff9a8f" : "#b3261e"
  readonly property color hover: Qt.alpha(text, 0.06)
  readonly property color selected: Qt.alpha(accent, dark ? 0.22 : 0.14)

  readonly property int small: Application.font.pixelSize > 0 ? Math.max(12, Math.round(Application.font.pixelSize * 0.88)) : 12
  readonly property int body: Application.font.pixelSize > 0 ? Application.font.pixelSize : 14
  readonly property int heading: Math.round(body * 1.25)
  readonly property int title: Math.round(body * 1.7)
  readonly property int radius: 6
}

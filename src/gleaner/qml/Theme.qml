pragma Singleton
import QtQuick

QtObject {
  // From the desktop, set by Main: "dark", "light" or "", and "#rrggbb" or "".
  property string scheme
  property string systemAccent

  readonly property bool dark: scheme !== "" ? scheme === "dark" : Application.styleHints.colorScheme === Qt.ColorScheme.Dark

  readonly property color window: dark ? "#1b1d21" : "#f3f4f5"
  readonly property color pane: dark ? "#22252a" : "#ffffff"
  readonly property color text: dark ? "#e7e9ec" : "#1c1f23"
  readonly property color muted: dark ? "#a3a9b2" : "#59616b"
  readonly property color line: dark ? "#363a41" : "#d9dce0"
  readonly property color accent: readable(Qt.color(systemAccent || (dark ? "#e2b04a" : "#855700")))
  readonly property color accentText: contrast(accent, Qt.color("#ffffff")) >= 4.5 ? "#ffffff" : "#000000"
  readonly property color danger: dark ? "#ff9a8f" : "#b3261e"
  readonly property color hover: Qt.alpha(text, 0.06)
  readonly property color selected: Qt.alpha(accent, dark ? 0.22 : 0.14)

  readonly property int small: Application.font.pixelSize > 0 ? Math.max(12, Math.round(Application.font.pixelSize * 0.88)) : 12
  readonly property int body: Application.font.pixelSize > 0 ? Application.font.pixelSize : 14
  readonly property int heading: Math.round(body * 1.25)
  readonly property int title: Math.round(body * 1.7)
  readonly property int radius: 6

  // WCAG contrast ratio.
  function contrast(a, b) {
    function luminance(c) {
      function part(v) { return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4) }
      return 0.2126 * part(c.r) + 0.7152 * part(c.g) + 0.0722 * part(c.b)
    }
    var la = luminance(a), lb = luminance(b)
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05)
  }
  // The color itself if it can be read on the app's backgrounds, else moved
  // toward white (dark theme) or black (light theme) until it can.
  function readable(color) {
    var end = dark ? 1 : 0
    for (var i = 0; i <= 20; i++) {
      var t = i / 20
      var c = Qt.rgba(color.r + (end - color.r) * t, color.g + (end - color.g) * t, color.b + (end - color.b) * t, 1)
      if (contrast(c, pane) >= 4.6 && contrast(c, window) >= 4.6) return c
    }
    return text
  }
}

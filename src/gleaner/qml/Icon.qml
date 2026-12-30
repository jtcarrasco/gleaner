import QtQuick
import QtQuick.Controls.Basic

// A tinted picture, not a control: ToolButton is what recolors an SVG.
ToolButton {
  property string glyph
  property color tint: Theme.muted
  property int size: 16

  icon.source: glyph ? Qt.resolvedUrl("icons/" + glyph + ".svg") : ""
  icon.color: tint
  icon.width: size
  icon.height: size
  implicitWidth: size
  implicitHeight: size
  padding: 0
  enabled: false
  focusPolicy: Qt.NoFocus
  background: null
  Accessible.ignored: true
}

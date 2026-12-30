import QtQuick
import QtQuick.Controls.Basic

ToolButton {
  id: control
  focusPolicy: Qt.TabFocus
  property string glyph
  property string label
  property color tint: Theme.text

  icon.source: glyph ? Qt.resolvedUrl("icons/" + glyph + ".svg") : ""
  icon.color: tint
  icon.width: 18
  icon.height: 18
  implicitWidth: 34
  implicitHeight: 34
  opacity: enabled ? 1 : 0.4
  Accessible.name: label
  ToolTip.text: label
  ToolTip.visible: hovered && label !== ""
  ToolTip.delay: 600
  background: Rectangle {
    radius: Theme.radius
    color: control.down ? Theme.selected : control.hovered ? Theme.hover : "transparent"
    border.width: control.visualFocus ? 2 : 0
    border.color: Theme.accent
  }
}

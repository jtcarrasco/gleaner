import QtQuick
import QtQuick.Controls.Basic

Button {
  id: control
  focusPolicy: Qt.TabFocus
  property bool danger: false
  property bool primary: false

  font.pixelSize: Theme.small
  leftPadding: 12
  rightPadding: 12
  implicitHeight: 32
  opacity: enabled ? 1 : 0.45
  contentItem: Text {
    text: control.text
    font: control.font
    color: control.primary || control.checked ? Theme.accentText : control.danger ? Theme.danger : Theme.text
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
    textFormat: Text.PlainText
  }
  background: Rectangle {
    radius: Theme.radius
    color: control.primary || control.checked ? Theme.accent
      : control.down ? Theme.selected : control.hovered ? Theme.hover : "transparent"
    border.width: control.visualFocus ? 2 : 1
    border.color: control.visualFocus ? (control.primary || control.checked ? Theme.text : Theme.accent)
      : control.danger ? Theme.danger : Theme.line
  }
}

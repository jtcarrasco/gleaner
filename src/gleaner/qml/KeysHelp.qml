import QtQuick
import QtQuick.Layouts

ColumnLayout {
  id: root
  property bool mac: false
  readonly property var keys: [
    { key: "j / k", action: "Next / previous article" },
    { key: "h", action: "Next unread article" },
    { key: mac ? "Fn+Left / Right" : "Home / End", action: "First / last article" },
    { key: mac ? "Return" : "Enter", action: "Open the article" },
    { key: "Space", action: "Open in browser" },
    { key: mac ? "Fn+Up / Down" : "Page Up / Down", action: "Scroll the article" },
    { key: "Esc", action: "Back" },
    { key: "r", action: "Mark read / unread" },
    { key: "f", action: "Star / unstar" },
    { key: "m", action: "Load more" },
    { key: "u", action: "Unread only / all" },
    { key: "n / p", action: "Next / previous feed" },
    { key: "o", action: "Show / hide a category's feeds" },
    { key: "q / R", action: "Refresh" },
    { key: ", / ?", action: "Settings and this list" }
  ].concat(mac ? [
    { key: "Cmd+,", action: "Settings" },
    { key: "Cmd+W", action: "Close the window and quit" },
    { key: "Cmd+Q", action: "Quit" }
  ] : [
    { key: "Ctrl+Q", action: "Quit" }
  ], [
    { key: "Right-click", action: "Mark read / unread in the list" }
  ])
  spacing: 8

  Text {
    text: "Keyboard"
    textFormat: Text.PlainText
    color: Theme.text
    font.pixelSize: Theme.heading
    font.bold: true
  }
  Text {
    Layout.fillWidth: true
    text: "Mostly the same keys as the FreshRSS website. The arrow keys work like j and k."
    textFormat: Text.PlainText
    wrapMode: Text.Wrap
    color: Theme.muted
    font.pixelSize: Theme.small
  }
  Repeater {
    model: root.keys
    RowLayout {
      id: entry
      required property var modelData
      Layout.fillWidth: true
      spacing: 12
      Rectangle {
        Layout.preferredWidth: 130
        implicitHeight: keyText.implicitHeight + 8
        radius: Theme.radius
        color: Theme.pane
        border.width: 1
        border.color: Theme.line
        Text {
          id: keyText
          anchors.centerIn: parent
          text: entry.modelData.key
          textFormat: Text.PlainText
          color: Theme.text
          font.pixelSize: Theme.small
          font.bold: true
        }
      }
      Text {
        Layout.fillWidth: true
        text: entry.modelData.action
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        color: Theme.text
        font.pixelSize: Theme.small
      }
    }
  }
}

import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Flickable {
  id: root
  required property var reader
  readonly property alias keyList: help.keys
  readonly property bool configured: reader.backend.configured
  readonly property bool ready: urlField.text.trim() !== "" && userField.text.trim() !== "" && passwordField.text !== ""

  function focusFirst() { (urlField.text === "" ? urlField : userField.text === "" ? userField : passwordField).forceActiveFocus() }
  function submit() {
    if (ready && !reader.connecting) reader.connectTo(urlField.text, userField.text, passwordField.text)
  }

  clip: true
  contentWidth: width
  contentHeight: form.implicitHeight + 80
  boundsBehavior: Flickable.StopAtBounds
  ScrollBar.vertical: ScrollBar {}

  Connections {
    target: root.reader.backend
    function onConfiguredChanged() { passwordField.clear() }
  }
  Connections {
    target: root.reader
    // Later, because the page has no size until it's shown.
    function onScrollSetup(where) { Qt.callLater(root.scrollTo, where) }
  }
  function scrollTo(where) {
    form.ensurePolished()
    var end = Math.max(0, contentHeight - height)
    var to = { up: contentY - 60, down: contentY + 60, pageUp: contentY - height * 0.9, pageDown: contentY + height * 0.9,
               top: 0, end: end, keys: form.y + help.y - 24 }[where]
    contentY = Math.max(0, Math.min(end, to))
  }

  component Field: TextField {
    id: field
    property string label
    Layout.fillWidth: true
    implicitHeight: 38
    color: Theme.text
    placeholderTextColor: Theme.muted
    selectionColor: Theme.accent
    selectedTextColor: Theme.accentText
    font.pixelSize: Theme.body
    Accessible.name: label
    onAccepted: root.submit()
    background: Rectangle {
      radius: Theme.radius
      color: Theme.pane
      border.width: field.activeFocus ? 2 : 1
      border.color: field.activeFocus ? Theme.accent : Theme.muted
    }
  }
  component Label: Text {
    textFormat: Text.PlainText
    color: Theme.text
    font.pixelSize: Theme.small
    font.bold: true
    Layout.topMargin: 8
  }
  component Note: Text {
    Layout.fillWidth: true
    textFormat: Text.PlainText
    wrapMode: Text.Wrap
    color: Theme.muted
    font.pixelSize: Theme.small
    lineHeight: 1.3
  }

  ColumnLayout {
    id: form
    width: Math.min(root.width - 48, 460)
    x: (root.width - width) / 2
    y: 40
    spacing: 8

    Text {
      Layout.fillWidth: true
      text: root.configured ? "Connection" : "Connect to FreshRSS"
      textFormat: Text.PlainText
      color: Theme.text
      font.pixelSize: Theme.title
      font.bold: true
    }
    Note {
      text: "Use your API password, not your web login. In FreshRSS, turn on Settings → Authentication → Allow API access, then set the password under Settings → Profile."
    }
    Label { text: "Server address" }
    Field { id: urlField; objectName: "urlField"; label: "Server address"; placeholderText: "https://rss.example.com"; text: root.reader.backend.serverUrl; inputMethodHints: Qt.ImhUrlCharactersOnly }
    Note {
      objectName: "httpNote"
      visible: /^\s*http:\/\/(?!(localhost|127\.0\.0\.1)([:\/]|\s*$))/i.test(urlField.text)
      text: "This address isn't encrypted. Others on the network could read your API password."
    }
    Label { text: "Username" }
    Field { id: userField; objectName: "userField"; label: "Username"; text: root.reader.backend.username }
    Label { text: "API password" }
    Field { id: passwordField; objectName: "passwordField"; label: "API password"; echoMode: TextInput.Password }
    Note {
      objectName: "tokenNote"
      text: "The password isn't saved. The login token it gets is kept in your "
        + (root.reader.desktop.mac ? "Mac's Keychain." : "system keyring.")
    }
    Text {
      objectName: "setupError"
      Layout.fillWidth: true
      visible: text !== ""
      text: root.reader.setupError
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
      color: Theme.danger
      font.pixelSize: Theme.body
      Accessible.role: Accessible.AlertMessage
      Accessible.name: text
    }
    RowLayout {
      Layout.topMargin: 8
      spacing: 8
      TextButton {
        objectName: "connectButton"
        primary: true
        enabled: root.ready && !root.reader.connecting
        text: root.reader.connecting ? "Connecting..." : root.configured ? "Reconnect" : "Connect"
        onClicked: root.submit()
      }
      TextButton {
        objectName: "disconnectButton"
        visible: root.configured
        danger: root.reader.confirmDisconnect
        text: root.reader.confirmDisconnect ? "Click to confirm" : "Disconnect"
        onClicked: root.reader.askDisconnect()
      }
    }
    Note {
      Layout.topMargin: 24
      text: "Gleaner is an independent client. Not affiliated with or endorsed by the FreshRSS project."
    }
    Text {
      Layout.topMargin: 24
      text: "Notifications"
      textFormat: Text.PlainText
      color: Theme.text
      font.pixelSize: Theme.heading
      font.bold: true
    }
    Switch {
      id: notify
      objectName: "notifySwitch"
      focusPolicy: Qt.TabFocus
      text: "Tell me about new articles"
      font.pixelSize: Theme.body
      leftPadding: 0
      checked: root.reader.desktop.notifyNew
      onToggled: root.reader.desktop.notifyNew = checked
      indicator: Rectangle {
        y: (notify.height - height) / 2
        implicitWidth: 40
        implicitHeight: 22
        radius: 11
        color: notify.checked ? Theme.accent : "transparent"
        border.width: notify.visualFocus ? 2 : 1
        border.color: notify.visualFocus ? Theme.text : notify.checked ? Theme.accent : Theme.muted
        Rectangle {
          x: notify.checked ? parent.width - width - 4 : 4
          y: 4
          width: 14
          height: 14
          radius: 7
          color: notify.checked ? Theme.accentText : Theme.muted
        }
      }
      contentItem: Text {
        leftPadding: 50
        text: notify.text
        textFormat: Text.PlainText
        font: notify.font
        color: Theme.text
        verticalAlignment: Text.AlignVCenter
      }
    }
    Note {
      objectName: "notifyHint"
      visible: text !== ""
      text: root.reader.desktop.notifyHint
      color: root.reader.desktop.notifyNew ? Theme.muted : Theme.danger
      Accessible.role: Accessible.AlertMessage
      Accessible.name: text
    }
    Note { text: "Gleaner checks every 5 minutes while it's open, and only tells you when its window is in the background." }
    KeysHelp { id: help; mac: root.reader.desktop.mac; objectName: "keysHelp"; Layout.topMargin: 24; Layout.fillWidth: true }
  }
}

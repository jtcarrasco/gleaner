import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Templates as T

ApplicationWindow {
  id: window
  required property var backend
  required property var desktop
  readonly property bool wide: width >= 1000

  width: 1280
  height: 820
  minimumWidth: 360
  minimumHeight: 420
  visible: true
  readonly property int unread: reader.counts[reader.readingList] || 0
  title: unread > 0 ? unread + " unread · Gleaner" : "Gleaner"
  color: Theme.window
  palette {
    window: Theme.window; windowText: Theme.text; base: Theme.pane; text: Theme.text
    button: Theme.pane; buttonText: Theme.text; highlight: Theme.accent; highlightedText: Theme.accentText
    toolTipBase: Theme.pane; toolTipText: Theme.text; mid: Theme.line; dark: Theme.muted; placeholderText: Theme.muted
  }

  Reader { id: reader; objectName: "reader"; backend: window.backend; desktop: window.desktop; wide: window.wide; windowActive: window.active }

  Binding { target: Theme; property: "scheme"; value: window.desktop.scheme }
  Binding { target: Theme; property: "systemAccent"; value: window.desktop.accent }
  onActiveChanged: if (active) desktop.refreshAppearance()
  Connections { target: Application.styleHints; function onColorSchemeChanged() { window.desktop.refreshAppearance() } }

  Shortcut { sequences: [StandardKey.Quit]; onActivated: Qt.quit() }
  // Ctrl is the Command key on a Mac.
  Shortcut { enabled: window.desktop.mac && window.backend.configured; sequence: "Ctrl+,"; onActivated: reader.settingsOpen = true }
  Shortcut { enabled: window.desktop.mac; sequence: "Ctrl+W"; onActivated: window.close() }

  // Text fields keep their own keys; whatever they and the buttons don't use
  // ends up in `keys`.
  function placeFocus() {
    if (reader.showSetup && !backend.configured) setup.focusFirst()
    else keys.forceActiveFocus()
  }
  Component.onCompleted: placeFocus()
  // A button that hides or can't be used any more must not keep the keys.
  function rescueFocus() {
    var item = window.activeFocusItem
    if (!item || !item.visible || !item.enabled) placeFocus()
  }
  Connections {
    target: reader
    function onShowSetupChanged() { window.placeFocus() }
    function onErrorTextChanged() { Qt.callLater(window.rescueFocus) }
    function onViewChanged() { Qt.callLater(window.rescueFocus) }
    function onArticleChanged() { Qt.callLater(window.rescueFocus) }
    function onItemsLoadingChanged() { Qt.callLater(window.rescueFocus) }
  }

  component Divider: Rectangle { color: Theme.line; Layout.fillHeight: true; implicitWidth: 1 }

  Item {
    id: keys
    anchors.fill: parent
    focus: true
    Keys.onPressed: function(event) {
      if (event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)) return
      // Qt's buttons only answer to Space.
      var button = window.activeFocusItem
      if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && button instanceof T.AbstractButton) {
        if (!event.isAutoRepeat) button.click()
        return
      }
      event.accepted = reader.handleKey(event.key, event.text, event.isAutoRepeat)
      // Enter and Space belong to the article again, not to the button used before.
      if (event.accepted && !reader.showSetup) keys.forceActiveFocus()
    }

    ColumnLayout {
      anchors.fill: parent
      spacing: 0

      RowLayout {
        Layout.fillWidth: true
        Layout.margins: 8
        spacing: 4
        IconButton {
          objectName: "backButton"
          visible: backend.configured && (reader.settingsOpen || (!window.wide && reader.view !== "home"))
          glyph: "back"
          label: "Back (Esc)"
          onClicked: reader.back()
        }
        Text {
          Layout.fillWidth: true
          Layout.leftMargin: 8
          text: reader.showSetup ? "Gleaner"
            : !window.wide && reader.view === "home" ? "Gleaner"
            : !window.wide && reader.view === "article" && reader.article ? reader.article.feedTitle
            : reader.streamTitle
          textFormat: Text.PlainText
          maximumLineCount: 1
          elide: Text.ElideRight
          color: Theme.text
          font.pixelSize: Theme.heading
          font.bold: true
        }
        IconButton {
          objectName: "refreshButton"
          visible: !reader.showSetup
          enabled: !spin.running
          glyph: "refresh"
          label: "Refresh (q)"
          onClicked: { hold.restart(); reader.refresh() }
          RotationAnimation on rotation {
            id: spin
            running: hold.running || (hold.held && backend.busy)
            from: 0; to: 360; duration: 900; loops: Animation.Infinite
            onStopped: parent.rotation = 0
          }
          // Long enough to see that a fast refresh happened.
          Timer { id: hold; property bool held: false; interval: 600; onRunningChanged: held = !running && backend.busy }
        }
        IconButton {
          objectName: "settingsButton"
          visible: backend.configured
          glyph: "settings"
          label: "Settings and keys (,)"
          onClicked: reader.settingsOpen = !reader.settingsOpen
        }
      }
      Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.line }

      Rectangle {
        objectName: "errorBar"
        Layout.fillWidth: true
        visible: reader.errorText !== "" && !reader.showSetup
        implicitHeight: errorRow.implicitHeight + 8
        color: Qt.alpha(Theme.danger, 0.12)
        RowLayout {
          id: errorRow
          anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 16; rightMargin: 8 }
          Text {
            objectName: "errorText"
            Layout.fillWidth: true
            text: reader.errorText
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            color: Theme.text
            font.pixelSize: Theme.body
            Accessible.role: Accessible.AlertMessage
            Accessible.name: text
          }
          IconButton { glyph: "close"; label: "Dismiss"; onClicked: reader.clearError() }
        }
      }

      Setup {
        id: setup
        objectName: "setup"
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: reader.showSetup
        reader: reader
      }

      RowLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: !reader.showSetup
        spacing: 0

        Sidebar {
          id: sidebar
          objectName: "sidebar"
          visible: window.wide || reader.view === "home"
          Layout.fillWidth: !window.wide
          Layout.preferredWidth: 260
          Layout.fillHeight: true
          reader: reader
        }
        Divider { visible: window.wide }
        Rectangle {
          visible: window.wide || reader.view === "items"
          Layout.fillWidth: !window.wide
          Layout.preferredWidth: Math.round(Math.max(380, window.width * 0.32))
          Layout.fillHeight: true
          color: Theme.pane
          ArticleList { id: articles; objectName: "articleList"; anchors.fill: parent; reader: reader }
        }
        Divider { visible: window.wide }
        Rectangle {
          visible: window.wide || reader.view === "article"
          Layout.fillWidth: true
          Layout.fillHeight: true
          color: Theme.pane
          ArticleView { objectName: "articleView"; anchors.fill: parent; reader: reader }
        }
      }
    }
  }
}

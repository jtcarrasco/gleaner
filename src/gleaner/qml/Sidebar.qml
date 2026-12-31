import QtQuick
import QtQuick.Controls.Basic

ListView {
  id: list
  required property var reader

  FontMetrics { id: bodyFont; font.pixelSize: Theme.body; font.bold: true }
  readonly property int rowHeight: Math.max(36, Math.ceil(bodyFont.height) + 14)

  clip: true
  topMargin: 8
  bottomMargin: 8
  boundsBehavior: Flickable.StopAtBounds
  keyNavigationEnabled: false // Reader handles the keys
  model: reader.sidebarRows
  ScrollBar.vertical: ScrollBar {}

  Connections {
    target: list.reader
    function onHomeCursorChanged() { list.positionViewAtIndex(list.reader.homeCursor, ListView.Contain); list.keptY = list.contentY }
  }

  // Folding replaces the rows, which would jump back to the top.
  property real keptY: 0
  onMovementEnded: keptY = contentY
  onModelChanged: Qt.callLater(function() {
    list.contentY = Math.max(list.originY - list.topMargin,
      Math.min(list.keptY, list.originY + list.contentHeight - list.height + list.bottomMargin))
  })

  delegate: ItemDelegate {
    id: row
    required property var modelData
    required property int index
    focusPolicy: Qt.TabFocus
    readonly property int unread: list.reader.counts[modelData.streamId] || 0
    readonly property bool folder: modelData.kind === "folder"
    readonly property bool open: folder && list.reader.unfolded[modelData.streamId] === true
    readonly property bool current: list.reader.homeShown ? list.reader.homeCursor === index : list.reader.streamId === modelData.streamId

    width: ListView.view.width
    height: list.rowHeight
    Accessible.name: modelData.label + (unread > 0 ? ", " + unread + " unread" : "")
    onClicked: list.reader.openStream(modelData.streamId, modelData.label)

    background: Rectangle {
      anchors.fill: parent
      anchors.leftMargin: 8
      anchors.rightMargin: 8
      radius: Theme.radius
      color: row.current ? Theme.selected : row.hovered ? Theme.hover : "transparent"
      border.width: row.visualFocus ? 2 : 0
      border.color: Theme.accent
    }
    contentItem: Item {
      IconButton {
        id: fold
        visible: row.folder
        x: 0
        anchors.verticalCenter: parent.verticalCenter
        implicitWidth: 24
        implicitHeight: 24
        icon.width: 14
        icon.height: 14
        glyph: "chevron"
        tint: Theme.muted
        rotation: row.open ? 90 : 0
        label: row.open ? "Hide feeds" : "Show feeds"
        onClicked: { list.keptY = list.contentY; list.reader.toggleFolder(row.modelData.streamId) }
      }
      Icon {
        id: picture
        x: row.modelData.kind === "feed" ? 40 : 26
        anchors.verticalCenter: parent.verticalCenter
        visible: favicon.status !== Image.Ready
        glyph: ({ all: "feed", starred: "star", folder: "folder", feed: "feed" })[row.modelData.kind]
      }
      Image {
        id: favicon
        anchors.fill: picture
        visible: status === Image.Ready
        source: row.modelData.kind === "feed" ? (list.reader.feedIcons[row.modelData.streamId] || "") : ""
        asynchronous: true
        sourceSize: Qt.size(32, 32)
        fillMode: Image.PreserveAspectFit
      }
      Text {
        anchors { left: picture.right; leftMargin: 10; right: count.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
        text: row.modelData.label
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
        color: Theme.text
        font.pixelSize: Theme.body
        font.bold: row.unread > 0 && row.modelData.kind !== "feed"
      }
      Text {
        id: count
        anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
        text: row.unread > 0 ? row.unread : ""
        textFormat: Text.PlainText
        color: row.current ? Theme.text : Theme.muted
        font.pixelSize: Theme.small
      }
    }
  }
}

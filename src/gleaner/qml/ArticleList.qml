import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "Model.js" as Model

ColumnLayout {
  id: root
  required property var reader
  spacing: 0

  RowLayout {
    Layout.fillWidth: true
    Layout.margins: 12
    spacing: 6
    TextButton { text: "Unread"; checked: root.reader.unreadOnly; onClicked: root.reader.filterUnread(true) }
    TextButton { text: "All"; checked: !root.reader.unreadOnly; onClicked: root.reader.filterUnread(false) }
    Item { Layout.fillWidth: true }
    TextButton {
      objectName: "markAllButton"
      visible: root.reader.streamId !== root.reader.starredStream
      enabled: root.reader.items.count > 0
      danger: root.reader.confirmMarkAll
      text: root.reader.confirmMarkAll ? "Click to confirm" : "Mark all read"
      onClicked: root.reader.askMarkAll()
    }
  }

  // Rows grow with the desktop's font: a two-line title and the feed's name.
  FontMetrics { id: bodyFont; font.pixelSize: Theme.body; font.bold: true }
  FontMetrics { id: smallFont; font.pixelSize: Theme.small }
  readonly property real textHeight: 2 * bodyFont.height + 3 + smallFont.height
  readonly property int rowHeight: Math.max(76, Math.ceil(textHeight) + 16)

  Text {
    objectName: "emptyText"
    Layout.fillWidth: true
    Layout.margins: 24
    visible: root.reader.items.count === 0
    text: root.reader.itemsLoading ? "Loading..." : root.reader.itemsFailed ? "Couldn't load this list."
      : root.reader.unreadOnly ? "Nothing unread here." : "No articles here."
    textFormat: Text.PlainText
    horizontalAlignment: Text.AlignHCenter
    color: Theme.muted
    font.pixelSize: Theme.body
  }

  ListView {
    id: list
    Layout.fillWidth: true
    Layout.fillHeight: true
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    reuseItems: true
    keyNavigationEnabled: false // Reader handles the keys
    model: root.reader.items
    currentIndex: root.reader.cursor
    highlightFollowsCurrentItem: false
    ScrollBar.vertical: ScrollBar {}
    onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)
    // Checked again once the layout settles: the end can seem reached for a
    // moment while rows are being added.
    function loadAtEnd() { if (atYEnd && count > 0 && visible) root.reader.loadMore() }
    onAtYEndChanged: if (atYEnd) Qt.callLater(loadAtEnd)

    delegate: ItemDelegate {
      id: row
      required property int index
      required property string itemId
      required property string title
      required property string feedId
      required property string feedTitle
      required property real published
      required property bool read
      required property bool starred
      required property string thumbnail
      readonly property bool current: ListView.isCurrentItem

      width: ListView.view.width
      height: root.rowHeight
      focusPolicy: Qt.TabFocus
      Accessible.name: title + ", " + feedTitle + (read ? "" : ", unread") + (starred ? ", starred" : "")
      onClicked: root.reader.openArticle(index)
      TapHandler { acceptedButtons: Qt.RightButton; onTapped: root.reader.toggleRow(row.index) }

      background: Rectangle {
        color: row.current ? Theme.selected : row.hovered ? Theme.hover : "transparent"
        Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: Theme.line; opacity: 0.6 }
        Rectangle { anchors.fill: parent; color: "transparent"; border.width: row.visualFocus ? 2 : 0; border.color: Theme.accent }
      }
      contentItem: Item {
        Rectangle {
          id: dot
          width: 8; height: 8; radius: 4
          anchors.verticalCenter: parent.verticalCenter
          color: row.read ? "transparent" : Theme.accent
        }
        Rectangle {
          id: tile
          anchors { left: dot.right; leftMargin: 10; verticalCenter: parent.verticalCenter }
          width: 52; height: 52
          color: Theme.hover
          clip: true
          Image {
            id: thumb
            anchors.fill: parent
            source: row.thumbnail
            visible: status === Image.Ready
            asynchronous: true
            fillMode: Image.PreserveAspectCrop
            sourceSize: Qt.size(104, 104)
            opacity: row.read && !row.current ? 0.6 : 1
          }
          Icon {
            anchors.centerIn: parent
            size: 20
            visible: thumb.status !== Image.Ready && favicon.status !== Image.Ready
            glyph: "feed"
            opacity: 0.7
          }
          Image {
            id: favicon
            anchors.centerIn: parent
            width: 22; height: 22
            visible: thumb.status !== Image.Ready && status === Image.Ready
            source: thumb.status === Image.Ready ? "" : (root.reader.feedIcons[row.feedId] || "")
            asynchronous: true
            fillMode: Image.PreserveAspectFit
            sourceSize: Qt.size(44, 44)
          }
        }
        Column {
          anchors { left: tile.right; leftMargin: 12; right: star.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
          spacing: 3
          Text {
            width: parent.width
            text: row.title
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
            color: row.read && !row.current ? Theme.muted : Theme.text
            font.pixelSize: Theme.body
            font.bold: !row.read
          }
          Text {
            width: parent.width
            text: [row.feedTitle, Model.relativeTime(row.published)].filter(Boolean).join("  ·  ")
            textFormat: Text.PlainText
            maximumLineCount: 1
            elide: Text.ElideRight
            color: row.current ? Theme.text : Theme.muted
            font.pixelSize: Theme.small
          }
        }
        Icon {
          id: star
          anchors { right: parent.right; verticalCenter: parent.verticalCenter }
          implicitWidth: row.starred ? size : 0
          visible: row.starred
          glyph: "star-filled"
          tint: Theme.accent
        }
      }
    }
    footer: Text {
      width: ListView.view ? ListView.view.width : 0
      // Same height whether loading or not, so the list doesn't shift.
      height: root.reader.continuation !== "" ? 40 : 0
      text: root.reader.itemsLoading && root.reader.loadingMore ? "Loading more..." : ""
      textFormat: Text.PlainText
      horizontalAlignment: Text.AlignHCenter
      verticalAlignment: Text.AlignVCenter
      color: Theme.muted
      font.pixelSize: Theme.small
    }
  }
}

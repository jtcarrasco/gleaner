import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "Model.js" as Model

Item {
  id: root
  required property var reader
  readonly property var article: reader.article

  Text {
    anchors.centerIn: parent
    visible: !root.article
    text: "Pick an article to read it here."
    textFormat: Text.PlainText
    color: Theme.muted
    font.pixelSize: Theme.body
  }

  Flickable {
    id: scroller
    objectName: "articleScroller"
    anchors.fill: parent
    visible: !!root.article
    clip: true
    contentWidth: width
    contentHeight: page.implicitHeight + 64
    boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: ScrollBar {}
    readonly property string shownId: root.article ? root.article.itemId : ""
    onShownIdChanged: contentY = 0
    Connections {
      target: root.reader
      function onScrollArticle(pages) {
        // A little less than a page, so a line or two carries over.
        var end = Math.max(0, scroller.contentHeight - scroller.height)
        scroller.contentY = Math.max(0, Math.min(end, scroller.contentY + pages * scroller.height * 0.9))
      }
    }

    ColumnLayout {
      id: page
      // A comfortable line length, however wide the pane is.
      width: Math.min(scroller.width - 48, 720)
      x: Math.max(24, (scroller.width - width) / 2)
      y: 24
      spacing: 14

      Text {
        objectName: "articleTitle"
        Layout.fillWidth: true
        text: root.article ? root.article.title : ""
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        color: Theme.text
        font.pixelSize: Theme.title
        font.bold: true
        Accessible.role: Accessible.Heading
        Accessible.name: text
      }
      Text {
        Layout.fillWidth: true
        text: root.article ? [root.article.feedTitle, root.article.author, Model.formatDate(root.article.published)].filter(Boolean).join("  ·  ") : ""
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        color: Theme.muted
        font.pixelSize: Theme.small
      }
      Flow {
        Layout.fillWidth: true
        Layout.bottomMargin: 8
        spacing: 8
        TextButton {
          objectName: "openButton"
          text: "Open in browser (Space)"
          enabled: !!root.article && root.article.url !== ""
          onClicked: root.reader.openInBrowser()
        }
        TextButton {
          objectName: "starButton"
          text: root.article && root.article.starred ? "Unstar (f)" : "Star (f)"
          onClicked: root.reader.setStarred(root.article.itemId, !root.article.starred)
        }
        TextButton {
          objectName: "readButton"
          text: root.article && root.article.read ? "Mark unread (r)" : "Mark read (r)"
          onClicked: root.reader.setRead(root.article.itemId, !root.article.read)
        }
      }
      Image {
        objectName: "heroImage"
        Layout.fillWidth: true
        Layout.preferredHeight: visible ? Math.min(420, width * implicitHeight / Math.max(1, implicitWidth)) : 0
        visible: status === Image.Ready
        source: root.article ? root.article.thumbnail : ""
        asynchronous: true
        fillMode: Image.PreserveAspectFit
        horizontalAlignment: Image.AlignLeft
        sourceSize.width: 1440
      }
      Text {
        objectName: "articleText"
        Layout.fillWidth: true
        text: root.article ? (root.article.summary || "This feed sends no text. Open the article in the browser to read it.") : ""
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        color: Theme.text
        font.pixelSize: Math.round(Theme.body * 1.1)
        lineHeight: 1.4
        Accessible.role: Accessible.Paragraph
        Accessible.name: text
      }
    }
  }
}

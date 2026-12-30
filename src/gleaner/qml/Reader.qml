import QtQuick

// The app's state and every action on it. Views show this and call into it.
Item {
  id: root
  visible: false

  required property var backend

  readonly property string readingList: "user/-/state/com.google/reading-list"
  readonly property string starredStream: "user/-/state/com.google/starred"

  // What a narrow window shows: "home" | "items" | "article".
  property string view: "home"
  property bool settingsOpen: false
  readonly property bool showSetup: !backend.configured || settingsOpen

  // ---- Sidebar
  property var categories: []
  property var unfolded: ({})
  property var counts: ({})          // stream id -> unread
  property var feedIcons: ({})       // feed id -> favicon URL
  property var sidebarRows: []
  property string sidebarShape: ""

  // ---- List
  property string streamId: ""
  property string streamLabel: ""
  readonly property string streamTitle: streamId === readingList ? (unreadOnly ? "All unread" : "All articles") : streamLabel
  property bool unreadOnly: true
  property ListModel items: ListModel {}
  property var indexById: ({})
  property string continuation: ""
  property bool itemsLoading: false
  property bool loadingMore: false
  property int cursor: -1
  property bool confirmMarkAll: false

  // ---- Article: a copy, so it stays put when the list behind it changes
  property var article: null

  // ---- Messages
  property string errorText: ""
  property string errorOp: ""
  property bool connecting: false
  property string setupError: ""
  property bool confirmDisconnect: false

  Component.onCompleted: if (backend.configured) start()

  function start() {
    backend.refresh()
    openStream(readingList, "All articles")
    view = "home"
  }
  function forget() {
    categories = []; unfolded = {}; counts = {}; feedIcons = {}; sidebarRows = []; sidebarShape = ""
    streamId = ""; streamLabel = ""; article = null; view = "home"
    clearItems()
    itemsLoading = false; loadingMore = false
    clearError()
  }

  // ---- Connection
  function connectTo(url, user, password) {
    setupError = ""
    connecting = true
    backend.connectServer(url.trim(), user.trim(), password)
  }
  function askDisconnect() {
    if (!confirmDisconnect) { confirmDisconnect = true; confirmTimer.restart(); return }
    confirmDisconnect = false
    backend.disconnectServer()
  }

  // ---- Navigation
  function back() {
    if (settingsOpen) { settingsOpen = false; return true }
    if (view === "article") { view = "items"; return true }
    if (view === "items") { view = "home"; return true }
    return false
  }
  function openStream(id, label) {
    streamId = id
    streamLabel = label
    view = "items"
    article = null
    clearItems()
    loadItems(false)
  }
  function openArticle(index) {
    if (index < 0 || index >= items.count) return
    cursor = index
    article = copyOf(index)
    view = "article"
    if (!article.read) setRead(article.itemId, true)
  }

  // ---- Sidebar data
  function toggleFolder(id) {
    var next = Object.assign({}, unfolded)
    if (next[id]) delete next[id]; else next[id] = true
    unfolded = next
    buildSidebar()
  }
  function buildSidebar() {
    var rows = [{ streamId: readingList, label: "All articles", kind: "all" },
                { streamId: starredStream, label: "Starred", kind: "starred" }]
    categories.forEach(function(c) {
      rows.push({ streamId: c.id, label: c.label, kind: "folder" })
      if (unfolded[c.id]) c.feeds.forEach(function(f) { rows.push({ streamId: f.id, label: f.title, kind: "feed" }) })
    })
    // Same rows: leave the list alone, so a refresh doesn't move it.
    var shape = JSON.stringify(rows)
    if (shape === sidebarShape) return
    sidebarShape = shape
    sidebarRows = rows
  }
  function takeOverview(overview) {
    var c = {}, icons = {}
    c[readingList] = overview.totalUnread
    overview.categories.forEach(function(category) {
      c[category.id] = category.unread
      category.feeds.forEach(function(feed) { c[feed.id] = feed.unread; if (feed.iconUrl) icons[feed.id] = feed.iconUrl })
    })
    categories = overview.categories
    counts = c
    feedIcons = icons
    buildSidebar()
  }
  function shiftCounts(feedId, by) {
    var c = Object.assign({}, counts)
    var ids = [readingList, feedId]
    categories.forEach(function(category) {
      if (category.feeds.some(function(f) { return f.id === feedId })) ids.push(category.id)
    })
    ids.forEach(function(id) { c[id] = Math.max(0, (c[id] || 0) + by) })
    counts = c
  }

  // ---- List data
  function clearItems() {
    items.clear()
    indexById = {}
    continuation = ""
    cursor = -1
    confirmMarkAll = false
  }
  function loadItems(more) {
    if (streamId === "") return
    if (more && (continuation === "" || itemsLoading)) return
    itemsLoading = true
    loadingMore = more
    if (errorOp === "items") clearError()
    backend.loadItems(streamId, unreadOnly, more ? continuation : "")
  }
  function loadMore() { loadItems(true) }
  function refresh() {
    backend.refresh()
    loadItems(false)
  }
  function filterUnread(on) {
    if (unreadOnly === on) return
    unreadOnly = on
    clearItems()
    loadItems(false)
  }
  function takePage(page) {
    itemsLoading = false
    if (!loadingMore) clearItems()
    page.items.forEach(function(it) {
      if (indexById[it.id] !== undefined) return
      indexById[it.id] = items.count
      items.append({ itemId: it.id, title: it.title, published: Number(it.published), author: it.author, url: it.url,
                     feedId: it.feedId, feedTitle: it.feedTitle, read: it.read, starred: it.starred,
                     summary: it.summary, thumbnail: it.thumbnail })
    })
    continuation = page.continuation
    if (cursor < 0 && items.count > 0) cursor = 0
  }
  function copyOf(index) {
    var row = items.get(index), copy = {}
    var keys = ["itemId", "title", "published", "author", "url", "feedId", "feedTitle", "read", "starred", "summary", "thumbnail"]
    keys.forEach(function(k) { copy[k] = row[k] })
    return copy
  }

  // ---- Edits: shown at once, corrected if the server refuses
  function show(id, key, value) {
    var index = indexById[id]
    var row = index === undefined ? null : items.get(index)
    var known = row || (article && article.itemId === id ? article : null)
    if (!known || known[key] === value) return
    var feedId = known.feedId
    if (row) items.setProperty(index, key, value)
    if (article && article.itemId === id) {
      var copy = Object.assign({}, article)
      copy[key] = value
      article = copy
    }
    if (key === "read") shiftCounts(feedId, value ? -1 : 1)
  }
  function setRead(id, read) { show(id, "read", read); backend.setRead(id, read) }
  function setStarred(id, starred) { show(id, "starred", starred); backend.setStarred(id, starred) }
  function toggleRow(index) {
    var row = items.get(index)
    if (row) setRead(row.itemId, !row.read)
  }
  function askMarkAll() {
    if (!confirmMarkAll) { confirmMarkAll = true; confirmTimer.restart(); return }
    confirmMarkAll = false
    backend.markAllRead(streamId)
  }
  function openInBrowser() {
    if (!article || article.url === "") return
    if (!article.read) setRead(article.itemId, true)
    backend.openLink(article.url)
  }

  // ---- Messages
  function clearError() { errorText = ""; errorOp = "" }

  Connections {
    target: root.backend
    function onConfiguredChanged(configured) {
      root.connecting = false
      root.forget()
      root.settingsOpen = false
      if (configured) {
        root.setupError = ""
        root.openStream(root.readingList, "All articles")
        root.view = "home"
      }
    }
    function onOverviewReady(overview) {
      if (root.errorOp === "refresh") root.clearError()
      root.takeOverview(overview)
    }
    function onItemsReady(stream, page) { if (stream === root.streamId) root.takePage(page) }
    function onItemStateChanged(id, state) { for (var key in state) root.show(id, key, state[key]) }
    function onMarkedAllRead(stream) {
      if (stream !== root.streamId) return
      if (root.unreadOnly) { root.loadItems(false); return }
      for (var i = 0; i < root.items.count; i++) root.items.setProperty(i, "read", true)
    }
    function onOperationFailed(op, message, id) {
      if (op === "connect") { root.connecting = false; root.setupError = message; return }
      if (op === "disconnect") { root.setupError = message; return }
      if (op === "items") root.itemsLoading = false
      root.errorOp = op
      root.errorText = message
    }
  }
  Timer {
    interval: 5 * 60 * 1000
    running: root.backend.configured
    repeat: true
    onTriggered: root.backend.refresh()
  }
  Timer {
    id: confirmTimer
    interval: 4000
    onTriggered: { root.confirmMarkAll = false; root.confirmDisconnect = false }
  }
}

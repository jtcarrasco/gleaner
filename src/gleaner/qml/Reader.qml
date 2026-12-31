import QtQuick

// The app's state and every action on it. Views show this and call into it.
Item {
  id: root
  visible: false

  required property var backend
  required property var desktop
  property bool windowActive: true
  property bool wide: true           // all three panes are visible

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
  property int homeCursor: 0         // selected sidebar row in a narrow window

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
  readonly property bool articleShown: article !== null && (wide || view === "article")
  readonly property bool homeShown: !wide && view === "home"
  signal scrollArticle(int pages)
  signal scrollSetup(string where)   // "up", "down", "pageUp", "pageDown", "top", "end", "keys"

  // ---- Messages
  property string errorText: ""
  property string errorOp: ""
  property bool itemsFailed: false   // the last load of the list
  property bool connecting: false
  property string setupError: ""
  property bool confirmDisconnect: false

  Component.onCompleted: if (backend.configured) start()

  function start() {
    buildSidebar()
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
    if (articleShown) { view = "items"; if (wide) article = null; return true }
    if (wide) return false
    if (view === "items") { view = "home"; return true }
    return false
  }
  function openStream(id, label) {
    streamId = id
    streamLabel = label
    homeCursor = Math.max(0, sidebarRows.findIndex(function(r) { return r.streamId === id }))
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
    var fresh = overview.totalUnread - (counts[readingList] === undefined ? overview.totalUnread : counts[readingList])
    if (fresh > 0 && !windowActive && desktop.notifyNew) desktop.notify(fresh)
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
    itemsFailed = false
    if (errorOp === "items") clearError()
    backend.loadItems(streamId, unreadOnly, more ? continuation : "")
  }
  function loadMore() { loadItems(true) }
  function refresh() {
    clearError()
    backend.retryLogin()
    backend.refresh()
    loadItems(false)
  }
  function timedRefresh() {
    // On a Mac a load can be waiting for the user to answer the Keychain.
    if (!desktop.mac || !backend.busy) backend.refresh()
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
    if (cursor >= 0 || items.count === 0) return
    var open = article ? indexById[article.itemId] : undefined
    // -1 while the open article isn't listed any more: "next" is then the first.
    cursor = open !== undefined ? open : articleShown ? -1 : 0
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
    var it = target()
    if (!it || it.url === "") return
    var id = it.itemId, url = it.url
    if (!it.read) setRead(id, true)
    backend.openLink(url)
  }

  // ---- Keyboard
  // What r, f and Space act on: the open article, else the selected row.
  function target() {
    if (articleShown) return article
    return homeShown || cursor < 0 ? null : (items.get(cursor) || null)
  }
  function select(index) {
    if (homeShown) { homeCursor = Math.max(0, Math.min(sidebarRows.length - 1, index)); return }
    if (items.count === 0) return
    index = Math.max(0, Math.min(items.count - 1, index))
    var forward = index > cursor
    if (!articleShown) cursor = index
    else if (index !== cursor || items.get(index).itemId !== article.itemId) openArticle(index)
    // The list's own trigger needs scrolling to the end, which reading
    // article by article in a narrow window never does.
    if (forward && cursor >= items.count - 5) loadMore()
  }
  function selectNextUnread() {
    if (homeShown) return
    for (var i = cursor + 1; i < items.count; i++) if (!items.get(i).read) { select(i); return }
    loadMore()
  }
  function stepStream(by) {
    var at = sidebarRows.findIndex(function(r) { return r.streamId === streamId })
    var row = sidebarRows[Math.max(0, Math.min(sidebarRows.length - 1, at + by))]
    if (row && row.streamId !== streamId) openStream(row.streamId, row.label)
  }
  function foldCurrent() {
    var row = sidebarRows[homeShown ? homeCursor : sidebarRows.findIndex(function(r) { return r.streamId === streamId })]
    if (!row) return
    if (row.kind === "folder") { toggleFolder(row.streamId); return }
    if (row.kind !== "feed") return
    var parent = categories.find(function(c) { return c.feeds.some(function(f) { return f.id === row.streamId }) })
    toggleFolder(parent.id)
    if (homeShown) homeCursor = sidebarRows.findIndex(function(r) { return r.streamId === parent.id })
    else openStream(parent.id, parent.label)
  }

  // Returns whether the key was used. `repeat`: the key is being held down.
  function handleKey(key, text, repeat) {
    if (key === Qt.Key_Escape) return back()
    if (text === "," || text === "?") {
      if (backend.configured && !repeat) {
        settingsOpen = !settingsOpen
        if (settingsOpen) scrollSetup(text === "?" ? "keys" : "top")
      }
      return true
    }
    if (showSetup) {
      var where = { j: "down", k: "up" }[text]
      if (key === Qt.Key_Down) where = "down"
      else if (key === Qt.Key_Up) where = "up"
      else if (key === Qt.Key_PageDown) where = "pageDown"
      else if (key === Qt.Key_PageUp) where = "pageUp"
      else if (key === Qt.Key_Home) where = "top"
      else if (key === Qt.Key_End) where = "end"
      if (where) scrollSetup(where)
      return where !== undefined
    }
    var here = homeShown ? homeCursor : cursor
    var last = (homeShown ? sidebarRows.length : items.count) - 1
    switch (key) {
    case Qt.Key_Down: select(here + 1); return true
    case Qt.Key_Up: select(here - 1); return true
    case Qt.Key_Home: select(0); return true
    case Qt.Key_End: select(last); return true
    case Qt.Key_PageDown: scrollArticle(1); return true
    case Qt.Key_PageUp: scrollArticle(-1); return true
    }
    switch (text) {
    case "j": select(here + 1); return true
    case "k": select(here - 1); return true
    case "h": selectNextUnread(); return true
    case "n": stepStream(1); return true
    case "p": stepStream(-1); return true
    }
    if (repeat) return false // holding a key down shouldn't toggle back and forth
    if (key === Qt.Key_Return || key === Qt.Key_Enter) {
      if (!homeShown) openArticle(cursor)
      else if (sidebarRows[homeCursor]) openStream(sidebarRows[homeCursor].streamId, sidebarRows[homeCursor].label)
      return true
    }
    var it = target()
    switch (text) {
    case " ": openInBrowser(); return true
    case "r": if (it) setRead(it.itemId, !it.read); return true
    case "f": if (it) setStarred(it.itemId, !it.starred); return true
    case "m": loadMore(); return true
    case "u": filterUnread(!unreadOnly); return true
    case "o": foldCurrent(); return true
    case "q": case "R": refresh(); return true
    }
    return false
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
        root.buildSidebar()
        root.openStream(root.readingList, "All articles")
        root.view = "home"
      }
    }
    function onOverviewReady(overview) {
      if (root.errorOp === "refresh") root.clearError()
      root.takeOverview(overview)
      // The server is back, or something arrived in a list that was empty.
      if (root.items.count === 0 && !root.itemsLoading
          && (root.itemsFailed || (root.unreadOnly && root.counts[root.streamId] > 0))) root.loadItems(false)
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
      if (op === "items") { root.itemsLoading = false; root.itemsFailed = true }
      root.errorOp = op
      root.errorText = message
    }
  }
  Timer {
    interval: 5 * 60 * 1000
    running: root.backend.configured
    repeat: true
    onTriggered: root.timedRefresh()
  }
  Timer {
    id: confirmTimer
    interval: 4000
    onTriggered: { root.confirmMarkAll = false; root.confirmDisconnect = false }
  }
}

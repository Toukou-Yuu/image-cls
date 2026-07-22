import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "components"
import "pages"

ApplicationWindow {
    id: window
    objectName: "mainWindow"
    width: appViewModel.initialWidth
    height: appViewModel.initialHeight
    minimumWidth: appViewModel.minimumWindowWidth
    minimumHeight: appViewModel.minimumWindowHeight
    visible: true
    color: PixelTheme.ink
    title: "IMAGE//INDEX"
    flags: Qt.Window | Qt.FramelessWindowHint

    readonly property real px: PixelTheme.hairline(Screen.devicePixelRatio)
    readonly property var pageNames: ["内容投影", "风格投影", "自动聚类", "待确认", "配置"]

    Shortcut { sequence: "Ctrl+1"; onActivated: appViewModel.switchPage(0) }
    Shortcut { sequence: "Ctrl+2"; onActivated: appViewModel.switchPage(1) }
    Shortcut { sequence: "Ctrl+3"; onActivated: appViewModel.switchPage(2) }
    Shortcut { sequence: "Ctrl+4"; onActivated: appViewModel.switchPage(3) }
    Shortcut { sequence: "Ctrl+5"; onActivated: appViewModel.switchPage(4) }
    Shortcut { sequence: "Ctrl+,"; onActivated: appViewModel.switchPage(4) }
    Shortcut { sequence: "P"; onActivated: appViewModel.toggleRemotePause() }
    Shortcut { sequence: "F6"; onActivated: nav.forceActiveFocus() }

    Rectangle {
        anchors.fill: parent
        anchors.margins: window.px
        color: PixelTheme.paper
        border.color: PixelTheme.ink
        border.width: 2 * window.px

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: window.px
            spacing: 0

            Rectangle {
                id: titleBar
                Layout.fillWidth: true
                Layout.preferredHeight: PixelTheme.topHeight
                color: PixelTheme.paper
                border.color: PixelTheme.ink
                border.width: window.px

                DragHandler {
                    target: null
                    acceptedButtons: Qt.LeftButton
                    onActiveChanged: if (active) window.startSystemMove()
                }
                TapHandler {
                    acceptedButtons: Qt.LeftButton
                    onDoubleTapped: window.visibility === Window.Maximized
                        ? window.showNormal() : window.showMaximized()
                }

                RowLayout {
                    anchors.fill: parent
                    spacing: 0

                    Rectangle {
                        Layout.preferredWidth: 270
                        Layout.fillHeight: true
                        color: PixelTheme.ink
                        PixelText {
                            anchors.centerIn: parent
                            text: "IMAGE//INDEX"
                            tone: "inverse"
                            mono: true
                            font.pixelSize: PixelTheme.displaySize
                            font.bold: true
                        }
                    }

                    Repeater {
                        model: [
                            { icon: "folder", label: "打开图库" },
                            { icon: "save", label: "保存视图" },
                            { icon: "search", label: "搜索" },
                            { icon: "list", label: "列表" },
                            { icon: "cluster", label: "关系" },
                            { icon: "terminal", label: "任务" },
                            { icon: "settings", label: "设置" }
                        ]
                        delegate: Rectangle {
                            id: toolCell
                            required property var modelData
                            required property int index
                            visible: titleBar.width >= 1500 || index < 3
                            Layout.preferredWidth: visible ? 58 : 0
                            Layout.fillHeight: true
                            color: toolMouse.pressed ? PixelTheme.ink : PixelTheme.paper
                            border.color: PixelTheme.ink
                            border.width: window.px
                            PixelIcon {
                                anchors.centerIn: parent
                                width: 20
                                height: 20
                                pixelScale: 2
                                name: toolCell.modelData.icon
                                foreground: toolMouse.pressed ? PixelTheme.paper : PixelTheme.ink
                            }
                            MouseArea {
                                id: toolMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                onClicked: {
                                    if (toolCell.index === 5) appViewModel.switchPage(3)
                                    else if (toolCell.index === 6) appViewModel.switchPage(4)
                                }
                            }
                            ToolTip.visible: toolMouse.containsMouse
                            ToolTip.text: toolCell.modelData.label
                        }
                    }

                    Rectangle {
                        Layout.preferredWidth: titleBar.width >= 1500 ? 214 : 180
                        Layout.fillHeight: true
                        color: PixelTheme.paper
                        border.color: PixelTheme.ink
                        border.width: window.px
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 10
                            PixelText {
                                Layout.fillWidth: true
                                text: window.pageNames[appViewModel.currentPage]
                                mono: true
                                font.bold: true
                            }
                            PixelText { text: "▼"; mono: true }
                        }
                    }

                    Rectangle {
                        Layout.preferredWidth: titleBar.width >= 1500 ? 190 : 160
                        Layout.fillHeight: true
                        color: PixelTheme.paper
                        border.color: PixelTheme.ink
                        border.width: window.px
                        Column {
                            anchors.centerIn: parent
                            spacing: 4
                            PixelText { text: "处理器"; mono: true; font.pixelSize: PixelTheme.microSize }
                            Row {
                                spacing: 7
                                PixelMeter { width: 110; value: appViewModel.systemStatus.cpu / 100 }
                                PixelText { text: appViewModel.systemStatus.cpu + "%"; mono: true }
                            }
                        }
                    }

                    Rectangle {
                        visible: titleBar.width >= 1500
                        Layout.preferredWidth: visible ? 168 : 0
                        Layout.fillHeight: true
                        color: PixelTheme.paper
                        border.color: PixelTheme.ink
                        border.width: window.px
                        Column {
                            anchors.centerIn: parent
                            spacing: 3
                            PixelText { text: "向量库"; mono: true; font.pixelSize: PixelTheme.microSize }
                            PixelText { text: "1.24B / 2.00B"; mono: true }
                        }
                    }

                    Rectangle {
                        objectName: "remoteActivityPanel"
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        color: PixelTheme.paper
                        border.color: PixelTheme.ink
                        border.width: window.px
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            spacing: 2
                            PixelText {
                                Layout.fillWidth: true
                                text: {
                                    var status = appViewModel.remotePaused
                                        ? "PROVIDER // 已暂停" : "PROVIDER"
                                    if (appViewModel.remoteActivity.failed > 0)
                                        status += " // " + appViewModel.remoteActivity.failed
                                            + " 个请求失败"
                                    return status
                                }
                                mono: true
                                font.pixelSize: PixelTheme.microSize
                                elide: Text.ElideRight
                            }
                            PixelText {
                                objectName: "remoteIdleStatus"
                                Layout.fillWidth: true
                                visible: !appViewModel.remoteActivity.visible
                                text: appViewModel.remotePaused ? "等待手动恢复" : "已就绪"
                                mono: true
                                font.bold: true
                                elide: Text.ElideRight
                            }
                            PixelText {
                                objectName: "remoteSingleTask"
                                Layout.fillWidth: true
                                visible: appViewModel.remoteActivity.visible
                                    && !appViewModel.remoteActivity.isBatch
                                text: appViewModel.remoteActivity.taskName
                                mono: true
                                font.bold: true
                                elide: Text.ElideMiddle
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                visible: appViewModel.remoteActivity.visible
                                    && appViewModel.remoteActivity.isBatch
                                spacing: 7
                                PixelText {
                                    Layout.preferredWidth: titleBar.width >= 1500 ? 112 : 82
                                    text: appViewModel.remoteActivity.taskName
                                    mono: true
                                    font.bold: true
                                    elide: Text.ElideRight
                                }
                                PixelMeter {
                                    objectName: "remoteBatchProgress"
                                    Layout.fillWidth: true
                                    value: appViewModel.remoteActivity.progress
                                    reducedMotion: appViewModel.reducedMotion
                                }
                                PixelText {
                                    text: "完成 " + appViewModel.remoteActivity.completed + "/"
                                        + appViewModel.remoteActivity.total
                                    mono: true
                                    font.pixelSize: PixelTheme.microSize
                                }
                            }
                        }
                    }

                    Rectangle {
                        Layout.preferredWidth: 42
                        Layout.fillHeight: true
                        color: appViewModel.remotePaused ? PixelTheme.ink : PixelTheme.paper
                        border.color: PixelTheme.ink
                        border.width: window.px
                        PixelIcon {
                            anchors.centerIn: parent
                            name: appViewModel.remotePaused ? "pause" : "status"
                            foreground: appViewModel.remotePaused ? PixelTheme.paper : PixelTheme.ink
                        }
                        MouseArea { anchors.fill: parent; onClicked: appViewModel.toggleRemotePause() }
                    }

                    Row {
                        Layout.preferredWidth: 96
                        Layout.fillHeight: true
                        Repeater {
                            model: ["_", "□", "X"]
                            delegate: Rectangle {
                                required property var modelData
                                required property int index
                                width: 32
                                height: titleBar.height
                                color: winMouse.pressed ? PixelTheme.ink : PixelTheme.paper
                                border.color: PixelTheme.ink
                                border.width: window.px
                                PixelText {
                                    anchors.centerIn: parent
                                    text: modelData
                                    mono: true
                                    tone: winMouse.pressed ? "inverse" : "normal"
                                }
                                MouseArea {
                                    id: winMouse
                                    anchors.fill: parent
                                    onClicked: {
                                        if (index === 0) window.showMinimized()
                                        else if (index === 1) {
                                            if (window.visibility === Window.Maximized) window.showNormal()
                                            else window.showMaximized()
                                        } else window.close()
                                    }
                                }
                            }
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 0

                Rectangle {
                    id: nav
                    Layout.preferredWidth: PixelTheme.navWidth
                    Layout.fillHeight: true
                    color: PixelTheme.paper
                    border.color: PixelTheme.ink
                    border.width: window.px
                    activeFocusOnTab: true

                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 0
                        Repeater {
                            model: [
                                { icon: "content", text: "内容" },
                                { icon: "style", text: "风格" },
                                { icon: "cluster", text: "聚类" },
                                { icon: "review", text: "待确认" },
                                { icon: "settings", text: "设置" }
                            ]
                            delegate: Rectangle {
                                id: navRow
                                required property var modelData
                                required property int index
                                Layout.fillWidth: true
                                Layout.preferredHeight: 70
                                color: appViewModel.currentPage === index ? PixelTheme.ink : PixelTheme.paper
                                border.color: PixelTheme.ink
                                border.width: window.px
                                Row {
                                    anchors.centerIn: parent
                                    spacing: 12
                                    PixelIcon {
                                        anchors.verticalCenter: parent.verticalCenter
                                        name: navRow.modelData.icon
                                        foreground: appViewModel.currentPage === navRow.index
                                            ? PixelTheme.paper : PixelTheme.ink
                                    }
                                    PixelText {
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: navRow.modelData.text
                                        tone: appViewModel.currentPage === navRow.index ? "inverse" : "normal"
                                        font.pixelSize: PixelTheme.titleSize
                                        font.bold: appViewModel.currentPage === navRow.index
                                    }
                                }
                                MouseArea {
                                    anchors.fill: parent
                                    onClicked: appViewModel.switchPage(navRow.index)
                                }
                            }
                        }
                        Item { Layout.fillHeight: true }
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 92
                            color: PixelTheme.paper
                            border.color: PixelTheme.ink
                            border.width: window.px
                            PixelPattern { anchors.fill: parent; opacity: 0.12; density: 1 }
                            Column {
                                anchors.centerIn: parent
                                spacing: 4
                                PixelText { text: "PHASE 1A"; mono: true; font.bold: true }
                                PixelText {
                                    text: appViewModel.catalogMode === "catalog"
                                        ? "LOCAL CATALOG / READ ONLY"
                                        : "NO CATALOG / READ ONLY"
                                    mono: true
                                    font.pixelSize: PixelTheme.microSize
                                }
                            }
                        }
                    }
                }

                StackLayout {
                    id: pages
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    currentIndex: appViewModel.currentPage
                    ContentPage { }
                    StylePage { }
                    ClusterPage { }
                    Loader {
                        id: reviewPageLoader
                        objectName: "reviewPageLoader"
                        active: StackLayout.isCurrentItem
                        source: "pages/ReviewPage.qml"
                    }
                    SettingsPage { }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: PixelTheme.statusHeight
                color: PixelTheme.paper
                border.color: PixelTheme.ink
                border.width: window.px
                RowLayout {
                    anchors.fill: parent
                    spacing: 0
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        color: PixelTheme.paper
                        border.color: PixelTheme.ink
                        border.width: window.px
                        PixelText {
                            anchors.left: parent.left
                            anchors.leftMargin: 10
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - 20
                            text: appViewModel.toast
                            mono: true
                            font.pixelSize: PixelTheme.microSize
                            elide: Text.ElideRight
                        }
                    }
                    Repeater {
                        model: [
                            "DB " + appViewModel.systemStatus.database,
                            "CPU " + appViewModel.systemStatus.cpu + "%",
                            "RAM " + appViewModel.systemStatus.ram + "%",
                            "GPU " + (appViewModel.systemStatus.gpu === null ? "N/A" : appViewModel.systemStatus.gpu + "%"),
                            "QUEUE " + appViewModel.systemStatus.queueDepth
                        ]
                        delegate: Rectangle {
                            required property var modelData
                            Layout.preferredWidth: 118
                            Layout.fillHeight: true
                            color: PixelTheme.paper
                            border.color: PixelTheme.ink
                            border.width: window.px
                            PixelText {
                                anchors.centerIn: parent
                                text: modelData
                                mono: true
                                font.pixelSize: PixelTheme.microSize
                            }
                        }
                    }
                }
            }
        }

        Rectangle {
            z: 100
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.topMargin: PixelTheme.topHeight
            height: visible ? 30 : 0
            visible: appViewModel.fontDiagnostic.length > 0
            color: PixelTheme.ink
            PixelText {
                anchors.centerIn: parent
                text: "FONT FALLBACK // " + appViewModel.fontDiagnostic
                tone: "inverse"
                mono: true
                font.bold: true
            }
        }
    }

    MouseArea {
        width: 14
        height: 14
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        cursorShape: Qt.SizeFDiagCursor
        onPressed: window.startSystemResize(Qt.RightEdge | Qt.BottomEdge)
    }
}

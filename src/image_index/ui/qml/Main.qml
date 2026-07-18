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
        anchors.margins: 1
        color: PixelTheme.paper
        border.color: PixelTheme.ink
        border.width: 2

        ColumnLayout {
            anchors.fill: parent
            spacing: 0

            Rectangle {
                id: titleBar
                Layout.fillWidth: true
                Layout.preferredHeight: PixelTheme.topHeight
                color: PixelTheme.ink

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
                    anchors.leftMargin: 14
                    spacing: 12
                    Text {
                        text: "IMAGE//INDEX"
                        color: PixelTheme.paperBright
                        font.family: PixelTheme.monoFont
                        font.pixelSize: 20
                        font.bold: true
                    }
                    Rectangle {
                        Layout.preferredWidth: 2
                        Layout.preferredHeight: 28
                        color: PixelTheme.paperBright
                    }
                    Text {
                        text: ["CONTENT", "STYLE", "CLUSTER", "REVIEW", "CONFIG"][appViewModel.currentPage]
                        color: PixelTheme.paperDark
                        font.family: PixelTheme.monoFont
                        font.pixelSize: PixelTheme.smallSize
                    }
                    Item { Layout.fillWidth: true }
                    PixelButton {
                        text: "RUN"
                        hint: "启动成功路径模拟任务"
                        onClicked: appViewModel.startDemoJob("success")
                    }
                    PixelButton {
                        text: "FAIL"
                        danger: true
                        hint: "启动可重试失败任务"
                        onClicked: appViewModel.startDemoJob("failure")
                    }
                    PixelButton {
                        text: appViewModel.remotePaused ? "REMOTE: PAUSED" : "REMOTE: ON"
                        selected: appViewModel.remotePaused
                        hint: "暂停或恢复全部远程请求（P）"
                        onClicked: appViewModel.toggleRemotePause()
                    }
                    Item {
                        id: windowButtons
                        Layout.preferredWidth: 126
                        Layout.fillHeight: true
                        Row {
                            anchors.fill: parent
                            Repeater {
                                model: ["—", "□", "×"]
                                delegate: Rectangle {
                                    required property var modelData
                                    required property int index
                                    width: 42
                                    height: titleBar.height
                                    color: buttonMouse.pressed ? PixelTheme.paperBright
                                        : buttonMouse.containsMouse ? PixelTheme.inkMuted : PixelTheme.ink
                                    Text {
                                        anchors.centerIn: parent
                                        text: modelData
                                        color: buttonMouse.pressed ? PixelTheme.ink : PixelTheme.paperBright
                                        font.family: PixelTheme.monoFont
                                        font.pixelSize: 18
                                    }
                                    MouseArea {
                                        id: buttonMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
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

                Rectangle {
                    width: 52
                    height: 2
                    y: parent.height - 3
                    color: PixelTheme.warning
                    opacity: appViewModel.reducedMotion ? 0 : 0.9
                    SequentialAnimation on x {
                        running: !appViewModel.reducedMotion
                        loops: Animation.Infinite
                        NumberAnimation {
                            from: 0
                            to: Math.max(0, titleBar.width - 52)
                            duration: 3600
                            easing.type: Easing.Linear
                        }
                        PauseAnimation { duration: 900 }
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
                    color: PixelTheme.paperDark
                    border.color: PixelTheme.ink
                    border.width: 1
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 10
                        spacing: 8
                        Text {
                            text: "PROJECTIONS"
                            color: PixelTheme.inkMuted
                            font.family: PixelTheme.monoFont
                            font.pixelSize: 10
                        }
                        Repeater {
                            model: ["01  内容相似", "02  视觉风格", "03  自动聚类", "04  待确认", "05  设置"]
                            delegate: PixelButton {
                                required property var modelData
                                required property int index
                                Layout.fillWidth: true
                                text: modelData
                                selected: appViewModel.currentPage === index
                                onClicked: appViewModel.switchPage(index)
                            }
                        }
                        Item { Layout.fillHeight: true }
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 104
                            color: PixelTheme.ink
                            Column {
                                anchors.centerIn: parent
                                spacing: 7
                                Text {
                                    text: "PHASE 0"
                                    color: PixelTheme.paperBright
                                    font.family: PixelTheme.monoFont
                                    font.pixelSize: PixelTheme.bodySize
                                    font.bold: true
                                }
                                Text {
                                    text: "DEMO DATA\nNO FILE IO\nNO REMOTE AI"
                                    color: PixelTheme.paperDark
                                    font.family: PixelTheme.monoFont
                                    font.pixelSize: 10
                                    lineHeight: 1.2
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
                    ContentPage {
                        opacity: StackLayout.isCurrentItem ? 1 : 0
                        Behavior on opacity {
                            NumberAnimation {
                                duration: appViewModel.reducedMotion ? 0 : PixelTheme.pageMotion
                                easing.type: Easing.OutCubic
                            }
                        }
                    }
                    StylePage {
                        opacity: StackLayout.isCurrentItem ? 1 : 0
                        Behavior on opacity {
                            NumberAnimation {
                                duration: appViewModel.reducedMotion ? 0 : PixelTheme.pageMotion
                                easing.type: Easing.OutCubic
                            }
                        }
                    }
                    ClusterPage {
                        opacity: StackLayout.isCurrentItem ? 1 : 0
                        Behavior on opacity {
                            NumberAnimation {
                                duration: appViewModel.reducedMotion ? 0 : PixelTheme.pageMotion
                                easing.type: Easing.OutCubic
                            }
                        }
                    }
                    ReviewPage {
                        opacity: StackLayout.isCurrentItem ? 1 : 0
                        Behavior on opacity {
                            NumberAnimation {
                                duration: appViewModel.reducedMotion ? 0 : PixelTheme.pageMotion
                                easing.type: Easing.OutCubic
                            }
                        }
                    }
                    SettingsPage {
                        opacity: StackLayout.isCurrentItem ? 1 : 0
                        Behavior on opacity {
                            NumberAnimation {
                                duration: appViewModel.reducedMotion ? 0 : PixelTheme.pageMotion
                                easing.type: Easing.OutCubic
                            }
                        }
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: PixelTheme.statusHeight
                color: PixelTheme.ink
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 12
                    anchors.rightMargin: 12
                    spacing: 16
                    Text {
                        text: appViewModel.toast
                        color: PixelTheme.paperBright
                        font.family: PixelTheme.monoFont
                        font.pixelSize: 10
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Text {
                        text: "DB " + appViewModel.systemStatus.database
                            + "  QUEUE " + appViewModel.systemStatus.queueDepth
                            + "  CPU " + appViewModel.systemStatus.cpu + "%"
                            + "  RAM " + appViewModel.systemStatus.ram + "%"
                            + "  GPU " + (appViewModel.systemStatus.gpu === null
                                ? "N/A" : appViewModel.systemStatus.gpu + "%")
                        color: PixelTheme.paperDark
                        font.family: PixelTheme.monoFont
                        font.pixelSize: 10
                    }
                }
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

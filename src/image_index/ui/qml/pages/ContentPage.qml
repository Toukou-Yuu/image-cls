import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: page
    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: PixelTheme.paper

            ColumnLayout {
                anchors.fill: parent
                spacing: 0
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 48
                    color: PixelTheme.paperBright
                    border.color: PixelTheme.ink
                    border.width: 1
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 14
                        anchors.rightMargin: 14
                        Text {
                            text: "内容相似 / CONTENT PROJECTION"
                            color: PixelTheme.ink
                            font.family: PixelTheme.monoFont
                            font.pixelSize: PixelTheme.bodySize
                            font.bold: true
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: "主题与场景优先 · 1,000 DEMO ITEMS"
                            color: PixelTheme.inkMuted
                            font.family: PixelTheme.uiFont
                            font.pixelSize: PixelTheme.smallSize
                        }
                    }
                }

                ListView {
                    id: groupList
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    spacing: 0
                    model: appViewModel.contentGroups
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                    delegate: Item {
                        id: groupDelegate
                        required property var modelData
                        width: groupList.width
                        height: 190
                        Column {
                            anchors.fill: parent
                            spacing: 0
                            Rectangle {
                                width: parent.width
                                height: 34
                                color: PixelTheme.ink
                                Row {
                                    anchors.fill: parent
                                    anchors.leftMargin: 12
                                    anchors.rightMargin: 12
                                    spacing: 12
                                    Text {
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: groupDelegate.modelData.title
                                        color: PixelTheme.paperBright
                                        font.family: PixelTheme.uiFont
                                        font.pixelSize: PixelTheme.bodySize
                                        font.bold: true
                                    }
                                    Text {
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: "[" + groupDelegate.modelData.count + "]"
                                        color: PixelTheme.paperDark
                                        font.family: PixelTheme.monoFont
                                        font.pixelSize: PixelTheme.smallSize
                                    }
                                }
                            }
                            ListView {
                                id: strip
                                width: parent.width
                                height: 156
                                orientation: ListView.Horizontal
                                clip: true
                                spacing: 8
                                leftMargin: 10
                                rightMargin: 10
                                topMargin: 8
                                model: groupDelegate.modelData.items
                                boundsBehavior: Flickable.StopAtBounds
                                ScrollBar.horizontal: ScrollBar { policy: ScrollBar.AsNeeded }
                                delegate: Item {
                                    id: thumb
                                    required property var modelData
                                    width: 156
                                    height: 132
                                    y: mouse.pressed && !appViewModel.reducedMotion ? 1 : 0
                                    Rectangle {
                                        id: thumbFrame
                                        anchors.fill: parent
                                        color: PixelTheme.paperBright
                                        border.color: appViewModel.selected.id === thumb.modelData.id
                                            ? PixelTheme.warning : PixelTheme.ink
                                        border.width: appViewModel.selected.id === thumb.modelData.id ? 3 : 1
                                        Image {
                                            anchors.left: parent.left
                                            anchors.right: parent.right
                                            anchors.top: parent.top
                                            height: 96
                                            anchors.margins: 4
                                            source: thumb.modelData.imageUrl
                                            fillMode: Image.PreserveAspectCrop
                                            asynchronous: true
                                            smooth: false
                                        }
                                        Text {
                                            anchors.left: parent.left
                                            anchors.right: parent.right
                                            anchors.bottom: parent.bottom
                                            anchors.margins: 6
                                            text: thumb.modelData.title + "  "
                                                + Math.round(thumb.modelData.similarity * 100) + "%"
                                            color: PixelTheme.ink
                                            font.family: PixelTheme.monoFont
                                            font.pixelSize: 10
                                            elide: Text.ElideRight
                                        }
                                    }
                                    MouseArea {
                                        id: mouse
                                        anchors.fill: parent
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: {
                                            appViewModel.selectMockItem(thumb.modelData.id)
                                            flash.restart()
                                        }
                                    }
                                    SequentialAnimation {
                                        id: flash
                                        running: false
                                        ColorAnimation {
                                            target: thumbFrame
                                            property: "color"
                                            to: PixelTheme.ink
                                            duration: appViewModel.reducedMotion ? 0 : 55
                                        }
                                        ColorAnimation {
                                            target: thumbFrame
                                            property: "color"
                                            to: PixelTheme.paperBright
                                            duration: appViewModel.reducedMotion ? 0 : 110
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        InspectorPanel {
            Layout.preferredWidth: PixelTheme.inspectorWidth
            Layout.fillHeight: true
            contextLabel: "内容检查器"
        }
    }
}

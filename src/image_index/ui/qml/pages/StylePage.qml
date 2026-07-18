import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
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
                    Layout.preferredHeight: 70
                    color: PixelTheme.ink
                    RowLayout {
                        anchors.fill: parent
                        anchors.margins: 14
                        Column {
                            Text {
                                text: "视觉风格 / STYLE FAMILIES"
                                color: PixelTheme.paperBright
                                font.family: PixelTheme.monoFont
                                font.pixelSize: PixelTheme.titleSize
                                font.bold: true
                            }
                            Text {
                                text: "忽略人物与场景，只观察画法、色彩、笔触和材质"
                                color: PixelTheme.paperDark
                                font.family: PixelTheme.uiFont
                                font.pixelSize: PixelTheme.smallSize
                            }
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: "12 STYLE BOARDS"
                            color: PixelTheme.paperBright
                            font.family: PixelTheme.monoFont
                            font.pixelSize: PixelTheme.smallSize
                        }
                    }
                }
                GridView {
                    id: styleGrid
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    cellWidth: Math.max(238, Math.floor((width - 1) / 3))
                    cellHeight: 226
                    model: appViewModel.styleCards
                    leftMargin: 12
                    topMargin: 12
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Item {
                        id: styleCard
                        required property var modelData
                        width: styleGrid.cellWidth
                        height: styleGrid.cellHeight
                        Rectangle {
                            anchors.fill: parent
                            anchors.margins: 6
                            color: PixelTheme.paperBright
                            border.color: appViewModel.selected.id === modelData.id
                                ? PixelTheme.warning : PixelTheme.ink
                            border.width: 2
                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 8
                                spacing: 7
                                Image {
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 130
                                    source: styleCard.modelData.imageUrl
                                    fillMode: Image.PreserveAspectCrop
                                    asynchronous: true
                                    smooth: false
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Text {
                                        text: styleCard.modelData.title
                                        color: PixelTheme.ink
                                        font.family: PixelTheme.uiFont
                                        font.pixelSize: PixelTheme.bodySize
                                        font.bold: true
                                    }
                                    Item { Layout.fillWidth: true }
                                    Text {
                                        text: styleCard.modelData.count
                                        color: PixelTheme.inkMuted
                                        font.family: PixelTheme.monoFont
                                        font.pixelSize: PixelTheme.smallSize
                                    }
                                }
                                Text {
                                    text: "笔触 // 色彩 // 材质"
                                    color: PixelTheme.inkMuted
                                    font.family: PixelTheme.monoFont
                                    font.pixelSize: 10
                                }
                            }
                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: appViewModel.selectMockItem(styleCard.modelData.id)
                            }
                        }
                    }
                }
            }
        }
        InspectorPanel {
            Layout.preferredWidth: PixelTheme.inspectorWidth
            Layout.fillHeight: true
            contextLabel: "风格检查器"
        }
    }
}

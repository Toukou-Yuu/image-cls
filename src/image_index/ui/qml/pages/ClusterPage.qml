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
            color: PixelTheme.ink
            ColumnLayout {
                anchors.fill: parent
                spacing: 0
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 60
                    color: PixelTheme.paperBright
                    border.color: PixelTheme.ink
                    Text {
                        anchors.left: parent.left
                        anchors.leftMargin: 14
                        anchors.verticalCenter: parent.verticalCenter
                        text: "自动聚类 / CLUSTER OVERVIEW     15 CLUSTERS + NOISE"
                        color: PixelTheme.ink
                        font.family: PixelTheme.monoFont
                        font.pixelSize: PixelTheme.bodySize
                        font.bold: true
                    }
                }
                GridView {
                    id: clusterGrid
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    cellWidth: Math.max(250, Math.floor((width - 1) / 3))
                    cellHeight: 190
                    model: appViewModel.clusterCards
                    leftMargin: 10
                    topMargin: 10
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Rectangle {
                        id: clusterCard
                        required property var modelData
                        width: clusterGrid.cellWidth - 10
                        height: clusterGrid.cellHeight - 10
                        color: modelData.title === "噪声池" ? PixelTheme.paperDark : PixelTheme.paper
                        border.color: appViewModel.selected.id === modelData.id
                            ? PixelTheme.warning : PixelTheme.paperBright
                        border.width: appViewModel.selected.id === modelData.id ? 3 : 1
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 8
                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    text: clusterCard.modelData.title
                                    color: PixelTheme.ink
                                    font.family: PixelTheme.monoFont
                                    font.pixelSize: PixelTheme.bodySize
                                    font.bold: true
                                }
                                Item { Layout.fillWidth: true }
                                Text {
                                    text: clusterCard.modelData.count + " ITEMS"
                                    color: PixelTheme.inkMuted
                                    font.family: PixelTheme.monoFont
                                    font.pixelSize: 10
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                spacing: 4
                                Repeater {
                                    model: clusterCard.modelData.imageUrls
                                    delegate: Image {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true
                                        source: modelData
                                        fillMode: Image.PreserveAspectCrop
                                        asynchronous: true
                                        smooth: false
                                    }
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    text: "DENSITY"
                                    color: PixelTheme.ink
                                    font.family: PixelTheme.monoFont
                                    font.pixelSize: 10
                                }
                                PixelMeter {
                                    Layout.fillWidth: true
                                    value: clusterCard.modelData.density
                                }
                            }
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: appViewModel.selectMockItem(clusterCard.modelData.id)
                        }
                    }
                }
            }
        }
        InspectorPanel {
            Layout.preferredWidth: PixelTheme.inspectorWidth
            Layout.fillHeight: true
            contextLabel: "聚类检查器"
        }
    }
}

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "../components"

Item {
    id: page
    readonly property real px: PixelTheme.hairline(Screen.devicePixelRatio)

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
                    Layout.preferredHeight: 50
                    color: PixelTheme.paper
                    border.color: PixelTheme.ink
                    border.width: page.px
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 12
                        PixelText {
                            text: "自动聚类 / CLUSTER OVERVIEW"
                            mono: true
                            font.bold: true
                        }
                        Item { Layout.fillWidth: true }
                        PixelText { text: "15 CLUSTERS + NOISE // HDBSCAN PREVIEW"; mono: true }
                    }
                }
                GridView {
                    id: clusterGrid
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    cellWidth: Math.max(236, Math.floor(width / 3))
                    cellHeight: 186
                    model: appViewModel.clusterCards
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Item {
                        id: clusterCard
                        required property var modelData
                        width: clusterGrid.cellWidth
                        height: clusterGrid.cellHeight
                        Rectangle {
                            anchors.fill: parent
                            anchors.margins: 6
                            color: PixelTheme.paper
                            border.color: PixelTheme.paper
                            border.width: appViewModel.selected.id === clusterCard.modelData.id
                                ? 4 * page.px : page.px
                            PixelPattern {
                                anchors.fill: parent
                                visible: clusterCard.modelData.title === "噪声池"
                                opacity: 0.10
                                density: 1
                            }
                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 7
                                spacing: 5
                                RowLayout {
                                    Layout.fillWidth: true
                                    PixelText { text: clusterCard.modelData.title; mono: true; font.bold: true }
                                    Item { Layout.fillWidth: true }
                                    PixelText {
                                        text: clusterCard.modelData.count + " ITEMS"
                                        mono: true
                                        font.pixelSize: PixelTheme.microSize
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    spacing: 3
                                    Repeater {
                                        model: clusterCard.modelData.imageUrls
                                        delegate: Image {
                                            required property var modelData
                                            Layout.fillWidth: true
                                            Layout.fillHeight: true
                                            source: modelData
                                            sourceSize: Qt.size(180, 210)
                                            fillMode: Image.PreserveAspectCrop
                                            asynchronous: true
                                            smooth: false
                                            mipmap: false
                                        }
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    PixelText { text: "DENSITY"; mono: true; font.pixelSize: PixelTheme.microSize }
                                    PixelMeter { Layout.fillWidth: true; value: clusterCard.modelData.density }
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
        }
        InspectorPanel {
            Layout.preferredWidth: PixelTheme.inspectorWidth
            Layout.fillHeight: true
            contextLabel: "选中簇"
        }
    }
}

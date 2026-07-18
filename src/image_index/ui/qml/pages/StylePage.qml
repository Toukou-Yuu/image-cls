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
            color: PixelTheme.paper
            border.color: PixelTheme.ink
            border.width: page.px
            ColumnLayout {
                anchors.fill: parent
                spacing: 0
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 58
                    color: PixelTheme.ink
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 14
                        anchors.rightMargin: 14
                        Column {
                            PixelText {
                                text: "视觉风格 / STYLE FAMILIES"
                                tone: "inverse"
                                mono: true
                                font.pixelSize: PixelTheme.titleSize
                                font.bold: true
                            }
                            PixelText {
                                text: "忽略人物与场景 // 画法 · 色彩 · 笔触 · 材质"
                                tone: "inverse"
                                font.pixelSize: PixelTheme.microSize
                            }
                        }
                        Item { Layout.fillWidth: true }
                        PixelText { text: "12 STYLE BOARDS"; tone: "inverse"; mono: true }
                    }
                }
                GridView {
                    id: styleGrid
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    cellWidth: Math.max(220, Math.floor(width / 3))
                    cellHeight: 214
                    model: appViewModel.styleCards
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Item {
                        id: styleCard
                        required property var modelData
                        width: styleGrid.cellWidth
                        height: styleGrid.cellHeight
                        Rectangle {
                            anchors.fill: parent
                            anchors.margins: 7
                            color: PixelTheme.paper
                            border.color: PixelTheme.ink
                            border.width: appViewModel.selected.id === styleCard.modelData.id
                                ? 3 * page.px : page.px
                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 6
                                spacing: 5
                                Image {
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 132
                                    source: styleCard.modelData.imageUrl
                                    sourceSize: Qt.size(440, 264)
                                    fillMode: Image.PreserveAspectCrop
                                    asynchronous: true
                                    smooth: false
                                    mipmap: false
                                }
                                Rectangle {
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 26
                                    color: appViewModel.selected.id === styleCard.modelData.id
                                        ? PixelTheme.ink : PixelTheme.paper
                                    RowLayout {
                                        anchors.fill: parent
                                        anchors.leftMargin: 5
                                        anchors.rightMargin: 5
                                        PixelText {
                                            text: styleCard.modelData.title
                                            tone: appViewModel.selected.id === styleCard.modelData.id
                                                ? "inverse" : "normal"
                                            font.bold: true
                                        }
                                        Item { Layout.fillWidth: true }
                                        PixelText {
                                            text: styleCard.modelData.count
                                            tone: appViewModel.selected.id === styleCard.modelData.id
                                                ? "inverse" : "normal"
                                            mono: true
                                        }
                                    }
                                }
                                PixelText {
                                    text: "笔触 // 色彩 // 材质"
                                    mono: true
                                    font.pixelSize: PixelTheme.microSize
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
            contextLabel: "风格特征"
        }
    }
}

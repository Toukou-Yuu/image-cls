import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

PixelPanel {
    id: panel
    property string contextLabel: "主题"
    readonly property real px: PixelTheme.hairline(Screen.devicePixelRatio)
    readonly property bool styleContext: contextLabel.indexOf("风格") >= 0
    readonly property bool clusterContext: contextLabel.indexOf("簇") >= 0
    readonly property string descriptionLabel: styleContext ? "风格描述"
        : clusterContext ? "簇摘要" : "场景"
    readonly property string tagsLabel: styleContext ? "风格特征"
        : clusterContext ? "簇特征" : "标签"
    readonly property string scoreLabel: styleContext ? "匹配度"
        : clusterContext ? "密度分布" : "相似度"
    color: PixelTheme.paper

    Flickable {
        anchors.fill: parent
        contentHeight: details.height
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        Column {
            id: details
            width: parent.width
            spacing: 0

            Rectangle {
                width: parent.width
                height: 38
                color: PixelTheme.paper
                border.color: PixelTheme.ink
                border.width: panel.px
                PixelText {
                    anchors.left: parent.left
                    anchors.leftMargin: 12
                    anchors.verticalCenter: parent.verticalCenter
                    text: panel.contextLabel
                    font.pixelSize: PixelTheme.titleSize
                    font.bold: true
                }
            }

            Rectangle {
                width: parent.width
                height: 230
                color: PixelTheme.paper
                border.color: PixelTheme.ink
                border.width: panel.px
                Image {
                    anchors.fill: parent
                    anchors.margins: 10
                    source: appViewModel.selected.imageUrl || ""
                    sourceSize: Qt.size(720, 440)
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    smooth: false
                    mipmap: false
                }
            }

            Rectangle {
                width: parent.width
                height: 94
                color: PixelTheme.paper
                border.color: PixelTheme.ink
                border.width: panel.px
                Column {
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 5
                    PixelText { text: panel.descriptionLabel; font.pixelSize: PixelTheme.titleSize; font.bold: true }
                    PixelText {
                        width: parent.width
                        text: appViewModel.selected.summary || "未选择"
                        wrapMode: Text.Wrap
                        lineHeight: 1.15
                    }
                }
            }

            Rectangle {
                width: parent.width
                height: 112
                color: PixelTheme.paper
                border.color: PixelTheme.ink
                border.width: panel.px
                Column {
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 7
                    PixelText { text: panel.tagsLabel; font.pixelSize: PixelTheme.titleSize; font.bold: true }
                    Flow {
                        width: parent.width
                        spacing: 6
                        Repeater {
                            model: appViewModel.selected.tags || []
                            delegate: Rectangle {
                                required property var modelData
                                width: tag.implicitWidth + 16
                                height: 24
                                color: PixelTheme.paper
                                border.color: PixelTheme.ink
                                border.width: panel.px
                                PixelText { id: tag; anchors.centerIn: parent; text: modelData }
                            }
                        }
                    }
                }
            }

            Rectangle {
                width: parent.width
                height: 142
                color: PixelTheme.paper
                border.color: PixelTheme.ink
                border.width: panel.px
                Column {
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 5
                    Row {
                        width: parent.width
                        PixelText { text: panel.scoreLabel; font.pixelSize: PixelTheme.titleSize; font.bold: true }
                        PixelText {
                            x: parent.width - width
                            text: (appViewModel.selected.similarity || 0).toFixed(2) + " (Top-1)"
                            mono: true
                        }
                    }
                    Row {
                        height: 68
                        spacing: 3
                        Repeater {
                            model: 24
                            Rectangle {
                                required property int index
                                width: 10
                                height: Math.max(2, 62 * Math.pow(0.88, index))
                                y: 66 - height
                                color: PixelTheme.ink
                            }
                        }
                    }
                    Row {
                        width: parent.width
                        PixelText { text: "0"; mono: true; font.pixelSize: PixelTheme.microSize }
                        PixelText { x: parent.width / 2 - width / 2; text: "0.50"; mono: true; font.pixelSize: PixelTheme.microSize }
                        PixelText { x: parent.width - width; text: "1.00"; mono: true; font.pixelSize: PixelTheme.microSize }
                    }
                }
            }

            Repeater {
                model: ["IMG_03456.png   0.92", "IMG_01287.png   0.89", "IMG_04512.png   0.87", "IMG_00231.png   0.84", "IMG_03310.png   0.83"]
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: details.width
                    height: 26
                    color: index === 0 ? PixelTheme.ink : PixelTheme.paper
                    border.color: PixelTheme.ink
                    border.width: panel.px
                    PixelText {
                        anchors.left: parent.left
                        anchors.leftMargin: 9
                        anchors.verticalCenter: parent.verticalCenter
                        text: (index + 1).toString().padStart(2, "0") + "  " + modelData
                        mono: true
                        tone: index === 0 ? "inverse" : "normal"
                        font.pixelSize: PixelTheme.microSize
                    }
                }
            }
        }
    }
}

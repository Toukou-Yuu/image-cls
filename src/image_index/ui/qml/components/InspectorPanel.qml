import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

PixelPanel {
    id: panel
    property string contextLabel: "主题"
    property bool showSimilaritySection: true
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

    ScrollView {
        id: detailsScroll
        objectName: "inspectorScrollView"
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        contentHeight: details.height
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        ScrollBar.vertical.policy: ScrollBar.AsNeeded
        Component.onCompleted: contentItem.boundsBehavior = Flickable.StopAtBounds

        Column {
            id: details
            width: detailsScroll.availableWidth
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
                    smooth: true
                    mipmap: true
                }
            }

            Rectangle {
                objectName: "inspectorDescriptionSection"
                width: parent.width
                height: Math.max(94, descriptionContent.height + 20)
                color: PixelTheme.paper
                border.color: PixelTheme.ink
                border.width: panel.px
                Column {
                    id: descriptionContent
                    x: 10
                    y: 10
                    width: parent.width - 20
                    spacing: 5
                    PixelText {
                        text: panel.descriptionLabel
                        font.pixelSize: PixelTheme.titleSize
                        font.bold: true
                    }
                    PixelText {
                        width: parent.width
                        text: appViewModel.selected.summary || "未选择"
                        wrapMode: Text.Wrap
                        lineHeight: 1.15
                    }
                }
            }

            Rectangle {
                objectName: "inspectorTagsSection"
                width: parent.width
                height: Math.max(112, tagsContent.height + 20)
                color: PixelTheme.paper
                border.color: PixelTheme.ink
                border.width: panel.px
                Column {
                    id: tagsContent
                    x: 10
                    y: 10
                    width: parent.width - 20
                    spacing: 7
                    PixelText {
                        text: panel.tagsLabel
                        font.pixelSize: PixelTheme.titleSize
                        font.bold: true
                    }
                    Flow {
                        id: tagsFlow
                        objectName: "inspectorTagsFlow"
                        width: parent.width
                        height: childrenRect.height
                        spacing: 6
                        Repeater {
                            model: appViewModel.selected.tags || []
                            delegate: Rectangle {
                                required property var modelData
                                width: Math.min(tagsFlow.width, tag.implicitWidth + 16)
                                height: 24
                                color: PixelTheme.paper
                                border.color: PixelTheme.ink
                                border.width: panel.px
                                PixelText {
                                    id: tag
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    anchors.leftMargin: 8
                                    anchors.rightMargin: 8
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: modelData
                                    elide: Text.ElideRight
                                }
                            }
                        }
                    }
                }
            }

            Rectangle {
                visible: panel.showSimilaritySection
                width: parent.width
                height: visible ? 142 : 0
                color: PixelTheme.paper
                border.color: PixelTheme.ink
                border.width: panel.px
                Column {
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 5
                    Row {
                        width: parent.width
                        PixelText {
                            text: panel.scoreLabel
                            font.pixelSize: PixelTheme.titleSize
                            font.bold: true
                        }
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
        }
    }
}

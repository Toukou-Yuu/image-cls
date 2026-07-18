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
                    Layout.preferredHeight: 48
                    color: PixelTheme.paper
                    border.color: PixelTheme.ink
                    border.width: page.px
                    RowLayout {
                        anchors.fill: parent
                        anchors.margins: 7
                        spacing: 7
                        PixelInput {
                            Layout.fillWidth: true
                            placeholderText: "搜索图片、场景或标签"
                        }
                        PixelButton { text: "筛选"; iconName: "filter"; implicitWidth: 82 }
                        PixelButton { text: "紧凑"; iconName: "list"; implicitWidth: 82 }
                        PixelButton { text: "网格"; iconName: "grid"; selected: true; implicitWidth: 82 }
                        PixelButton { text: "参数"; iconName: "settings"; implicitWidth: 82 }
                        PixelButton { text: "···"; implicitWidth: 46 }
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
                    keyNavigationEnabled: true
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                    delegate: Item {
                        id: groupDelegate
                        required property var modelData
                        width: groupList.width
                        height: 178

                        Column {
                            anchors.fill: parent
                            spacing: 0

                            Rectangle {
                                width: parent.width
                                height: 34
                                color: PixelTheme.paper
                                border.color: PixelTheme.ink
                                border.width: page.px
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 10
                                    anchors.rightMargin: 10
                                    spacing: 8
                                    PixelIcon { name: "content"; width: 16; height: 16 }
                                    PixelText {
                                        text: groupDelegate.modelData.title
                                        font.bold: true
                                    }
                                    PixelText {
                                        text: "(" + groupDelegate.modelData.count.toLocaleString() + ")"
                                        mono: true
                                    }
                                    Item { Layout.fillWidth: true }
                                    Rectangle {
                                        Layout.preferredWidth: 92
                                        Layout.preferredHeight: 22
                                        color: PixelTheme.paper
                                        border.color: PixelTheme.ink
                                        border.width: page.px
                                        PixelText {
                                            anchors.centerIn: parent
                                            text: "占比 " + (6.1 + index * 1.4).toFixed(1) + "%"
                                            mono: true
                                            font.pixelSize: PixelTheme.microSize
                                        }
                                    }
                                    PixelText { text: ">"; mono: true; font.bold: true }
                                }
                            }

                            ListView {
                                id: strip
                                width: parent.width
                                height: 144
                                orientation: ListView.Horizontal
                                clip: true
                                spacing: 8
                                leftMargin: 10
                                rightMargin: 10
                                topMargin: 7
                                bottomMargin: 7
                                model: groupDelegate.modelData.items
                                boundsBehavior: Flickable.StopAtBounds
                                ScrollBar.horizontal: ScrollBar { policy: ScrollBar.AsNeeded }

                                delegate: Item {
                                    id: thumb
                                    required property var modelData
                                    width: 176
                                    height: 126
                                    y: thumbMouse.pressed && !appViewModel.reducedMotion ? page.px : 0

                                    Rectangle {
                                        id: thumbFrame
                                        anchors.fill: parent
                                        color: PixelTheme.paper
                                        border.color: PixelTheme.ink
                                        border.width: appViewModel.selected.id === thumb.modelData.id
                                            ? 3 * page.px : page.px

                                        Image {
                                            anchors.left: parent.left
                                            anchors.right: parent.right
                                            anchors.top: parent.top
                                            height: 96
                                            anchors.margins: appViewModel.selected.id === thumb.modelData.id ? 5 : 3
                                            source: thumb.modelData.imageUrl
                                            sourceSize: Qt.size(352, 192)
                                            fillMode: Image.PreserveAspectCrop
                                            asynchronous: true
                                            smooth: false
                                            mipmap: false
                                        }
                                        PixelText {
                                            anchors.left: parent.left
                                            anchors.right: parent.right
                                            anchors.bottom: parent.bottom
                                            anchors.margins: 5
                                            text: thumb.modelData.title + "  "
                                                + Math.round(thumb.modelData.similarity * 100) + "%"
                                            mono: true
                                            font.pixelSize: PixelTheme.microSize
                                            elide: Text.ElideRight
                                        }
                                    }
                                    MouseArea {
                                        id: thumbMouse
                                        anchors.fill: parent
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: {
                                            appViewModel.selectMockItem(thumb.modelData.id)
                                            selectFlash.restart()
                                        }
                                    }
                                    SequentialAnimation {
                                        id: selectFlash
                                        PropertyAction { target: thumbFrame; property: "color"; value: PixelTheme.ink }
                                        PauseAnimation { duration: appViewModel.reducedMotion ? 0 : 45 }
                                        PropertyAction { target: thumbFrame; property: "color"; value: PixelTheme.paper }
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
            contextLabel: "主题"
        }
    }
}

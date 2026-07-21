import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "../components"

Item {
    id: page
    readonly property real px: PixelTheme.hairline(Screen.devicePixelRatio)
    readonly property bool catalogMode: appViewModel.catalogMode === "catalog"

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
                            id: searchField
                            objectName: "catalogSearchField"
                            Layout.fillWidth: true
                            placeholderText: page.catalogMode
                                ? "按文件名搜索已加载图片"
                                : "搜索图片、场景或标签"
                            onTextChanged: {
                                if (page.catalogMode) appViewModel.setCatalogQuery(text)
                            }
                        }
                        PixelButton {
                            text: "紧凑"
                            iconName: "list"
                            implicitWidth: 82
                            selected: appViewModel.galleryDensity === "compact"
                            onClicked: appViewModel.setGalleryDensity("compact")
                        }
                        PixelButton {
                            text: "网格"
                            iconName: "grid"
                            implicitWidth: 82
                            selected: appViewModel.galleryDensity === "comfortable"
                            onClicked: appViewModel.setGalleryDensity("comfortable")
                        }
                    }
                }

                ListView {
                    id: demoGroupList
                    objectName: "demoContentGroups"
                    visible: !page.catalogMode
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
                        width: demoGroupList.width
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
                                    PixelText { text: groupDelegate.modelData.title; font.bold: true }
                                    PixelText {
                                        text: "(" + groupDelegate.modelData.count.toLocaleString() + ")"
                                        mono: true
                                    }
                                    Item { Layout.fillWidth: true }
                                    PixelText {
                                        text: "DEMO GROUP"
                                        mono: true
                                        font.pixelSize: PixelTheme.microSize
                                    }
                                }
                            }
                            ListView {
                                id: demoStrip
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
                                    id: demoThumb
                                    required property var modelData
                                    width: 176
                                    height: 126
                                    Rectangle {
                                        id: demoFrame
                                        anchors.fill: parent
                                        color: PixelTheme.paper
                                        border.color: PixelTheme.ink
                                        border.width: appViewModel.selected.id === demoThumb.modelData.id
                                            ? 3 * page.px : page.px
                                        transform: Translate {
                                            y: demoMouse.pressed && !appViewModel.reducedMotion
                                                ? page.px : 0
                                        }
                                        Image {
                                            anchors.left: parent.left
                                            anchors.right: parent.right
                                            anchors.top: parent.top
                                            height: 96
                                            anchors.margins: 3
                                            source: demoThumb.modelData.imageUrl
                                            sourceSize: Qt.size(352, 192)
                                            fillMode: Image.PreserveAspectCrop
                                            asynchronous: true
                                            smooth: true
                                        }
                                        PixelText {
                                            anchors.left: parent.left
                                            anchors.right: parent.right
                                            anchors.bottom: parent.bottom
                                            anchors.margins: 5
                                            text: demoThumb.modelData.title
                                            mono: true
                                            font.pixelSize: PixelTheme.microSize
                                            elide: Text.ElideMiddle
                                        }
                                    }
                                    MouseArea {
                                        id: demoMouse
                                        anchors.fill: parent
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: appViewModel.selectMockItem(demoThumb.modelData.id)
                                    }
                                }
                            }
                        }
                    }
                }

                Rectangle {
                    id: catalogStatusHeader
                    visible: page.catalogMode
                    Layout.fillWidth: true
                    Layout.preferredHeight: visible ? 38 : 0
                    color: PixelTheme.ink
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        spacing: 10
                        PixelIcon {
                            name: "content"
                            foreground: PixelTheme.paper
                            width: 16
                            height: 16
                        }
                        PixelText { text: "等待内容分析"; tone: "inverse"; font.bold: true }
                        PixelText {
                            tone: "inverse"
                            mono: true
                            text: catalogStatusHeader.width < 850
                                ? "文件 " + appViewModel.ingestionStatus.discovered
                                    + " / 就绪 " + appViewModel.ingestionStatus.readyLocations
                                    + " / 排队 " + (appViewModel.ingestionStatus.retryPending
                                        + appViewModel.ingestionStatus.stabilizing)
                                : "文件 " + appViewModel.ingestionStatus.discovered
                                    + "  /  就绪 " + appViewModel.ingestionStatus.readyLocations
                                    + "  /  排队 " + (appViewModel.ingestionStatus.retryPending
                                        + appViewModel.ingestionStatus.stabilizing)
                                    + "  /  处理中 " + appViewModel.ingestionStatus.preprocessing
                                    + "  /  唯一 " + appViewModel.ingestionStatus.uniqueImages
                        }
                        Item { Layout.fillWidth: true }
                        PixelText {
                            visible: catalogStatusHeader.width >= 1100
                            tone: "inverse"
                            mono: true
                            font.pixelSize: PixelTheme.microSize
                            text: "重复位置 " + appViewModel.ingestionStatus.duplicateLocations
                                + "  失败 " + appViewModel.ingestionStatus.failed
                        }
                    }
                }

                GridView {
                    id: catalogGrid
                    objectName: "catalogGrid"
                    visible: page.catalogMode
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: appViewModel.galleryModel
                    readonly property real desiredWidth: appViewModel.galleryDensity === "compact"
                        ? 154 : 208
                    readonly property int columns: Math.max(1, Math.floor(width / desiredWidth))
                    cellWidth: Math.floor(width / columns)
                    cellHeight: appViewModel.galleryDensity === "compact"
                        ? 138 : Math.round((cellWidth - 10) * 0.72) + 30
                    cacheBuffer: height * 2
                    boundsBehavior: Flickable.StopAtBounds
                    keyNavigationEnabled: true
                    keyNavigationWraps: false
                    activeFocusOnTab: true
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    onContentYChanged: {
                        if (contentY + height >= contentHeight - cellHeight * 2)
                            appViewModel.loadNextCatalogPage()
                    }
                    Keys.onReturnPressed: {
                        if (currentItem) appViewModel.selectMockItem(currentItem.itemId)
                    }

                    delegate: Item {
                        id: catalogThumb
                        objectName: "catalogCard"
                        required property int index
                        required property string itemId
                        required property string title
                        required property string imageUrl
                        required property real similarity
                        width: catalogGrid.cellWidth
                        height: catalogGrid.cellHeight

                        Rectangle {
                            id: catalogFrame
                            anchors.fill: parent
                            anchors.margins: 5
                            color: PixelTheme.paper
                            border.color: PixelTheme.ink
                            border.width: appViewModel.selected.id === catalogThumb.itemId
                                ? 3 * page.px : page.px
                            transform: Translate {
                                y: catalogMouse.pressed && !appViewModel.reducedMotion
                                    ? page.px : 0
                            }
                            Image {
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.bottom: titleBar.top
                                anchors.margins: appViewModel.selected.id === catalogThumb.itemId ? 5 : 3
                                source: catalogThumb.imageUrl
                                sourceSize: Qt.size(256, 256)
                                fillMode: Image.PreserveAspectCrop
                                asynchronous: true
                                smooth: true
                                mipmap: true
                            }
                            Rectangle {
                                id: titleBar
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.bottom: parent.bottom
                                height: 26
                                color: PixelTheme.paper
                                border.color: PixelTheme.ink
                                border.width: page.px
                                PixelText {
                                    anchors.fill: parent
                                    anchors.leftMargin: 5
                                    anchors.rightMargin: 5
                                    verticalAlignment: Text.AlignVCenter
                                    text: catalogThumb.title
                                    mono: true
                                    font.pixelSize: PixelTheme.microSize
                                    elide: Text.ElideMiddle
                                }
                            }
                        }
                        MouseArea {
                            id: catalogMouse
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                catalogGrid.currentIndex = catalogThumb.index
                                catalogGrid.forceActiveFocus()
                                appViewModel.selectMockItem(catalogThumb.itemId)
                            }
                        }
                    }

                    PixelText {
                        anchors.centerIn: parent
                        visible: catalogGrid.count === 0
                        text: appViewModel.ingestionStatus.discovered > 0
                            ? "图片正在进入预处理队列…"
                            : "监听目录中尚未发现支持的图片"
                        mono: true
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

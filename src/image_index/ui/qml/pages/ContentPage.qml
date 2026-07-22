import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "../components"

Item {
    id: page
    objectName: "contentPage"
    readonly property real px: PixelTheme.hairline(Screen.devicePixelRatio)
    readonly property bool catalogMode: appViewModel.catalogMode === "catalog"
    readonly property bool wideInspectors: width >= 520 + PixelTheme.inspectorWidth * 2
    property int compactInspectorTab: 0

    Connections {
        target: appViewModel
        function onSearchChanged() {
            if (!page.wideInspectors && appViewModel.searchStatus !== "IDLE")
                page.compactInspectorTab = 1
        }
    }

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
                            enabled: page.catalogMode
                            placeholderText: page.catalogMode
                                ? "按文件名或已生成语义字段搜索" : "请先添加图库目录"
                            onTextChanged: if (page.catalogMode) appViewModel.setCatalogQuery(text)
                        }
                        PixelButton {
                            objectName: "searchByImageButton"
                            text: appViewModel.searchStatus === "SEARCHING" ? "取消搜索" : "以此图搜索"
                            iconName: "search"
                            implicitWidth: 112
                            enabled: page.catalogMode
                            onClicked: {
                                if (appViewModel.searchStatus === "SEARCHING") appViewModel.cancelSearch()
                                else {
                                    if (!page.wideInspectors) page.compactInspectorTab = 1
                                    appViewModel.searchBySelected()
                                }
                            }
                        }
                        PixelButton {
                            objectName: "compactThemeTabButton"
                            visible: !page.wideInspectors
                            text: "主题"
                            selected: page.compactInspectorTab === 0
                            implicitWidth: 92
                            onClicked: page.compactInspectorTab = 0
                        }
                        PixelButton {
                            objectName: "compactSimilarityTabButton"
                            visible: !page.wideInspectors
                            text: "相似 " + appViewModel.searchResultCount
                            selected: page.compactInspectorTab === 1
                            implicitWidth: 92
                            onClicked: page.compactInspectorTab = 1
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

                Rectangle {
                    visible: !page.catalogMode
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    color: PixelTheme.paper
                    Column {
                        anchors.centerIn: parent
                        width: Math.min(420, parent.width - 48)
                        spacing: 14
                        PixelIcon { anchors.horizontalCenter: parent.horizontalCenter; name: "folder"; width: 30; height: 30 }
                        PixelText {
                            width: parent.width
                            text: "尚未添加图库目录"
                            horizontalAlignment: Text.AlignHCenter
                            font.pixelSize: PixelTheme.titleSize
                            font.bold: true
                        }
                        PixelText {
                            width: parent.width
                            text: "添加本地目录后，图片会进入预处理与内容特征队列。原图保持只读。"
                            horizontalAlignment: Text.AlignHCenter
                            wrapMode: Text.Wrap
                        }
                        PixelButton {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: "添加图库目录"
                            iconName: "folder"
                            onClicked: appViewModel.chooseWatchRoot()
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
                        PixelIcon { name: "content"; foreground: PixelTheme.paper; width: 16; height: 16 }
                        PixelText {
                            text: "内容特征"
                            tone: "inverse"
                            font.bold: true
                        }
                        PixelText {
                            tone: "inverse"
                            mono: true
                            text: "文件 " + appViewModel.ingestionStatus.discovered
                                + " / 就绪 " + appViewModel.ingestionStatus.readyLocations
                                + " / 排队 " + (appViewModel.ingestionStatus.retryPending
                                    + appViewModel.ingestionStatus.stabilizing)
                                + " / 处理中 " + appViewModel.ingestionStatus.preprocessing
                        }
                        Item { Layout.fillWidth: true }
                        PixelText {
                            tone: "inverse"
                            mono: true
                            font.pixelSize: PixelTheme.microSize
                            text: "唯一 " + appViewModel.ingestionStatus.uniqueImages
                                + " / 失败 " + appViewModel.ingestionStatus.failed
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
                    readonly property real desiredWidth: appViewModel.galleryDensity === "compact" ? 154 : 208
                    readonly property int columns: Math.max(1, Math.floor(width / desiredWidth))
                    cellWidth: Math.floor(width / columns)
                    cellHeight: appViewModel.galleryDensity === "compact" ? 138 : Math.round((cellWidth - 10) * 0.72) + 30
                    cacheBuffer: height * 2
                    boundsBehavior: Flickable.StopAtBounds
                    keyNavigationEnabled: true
                    activeFocusOnTab: true
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    onContentYChanged: {
                        if (contentY + height >= contentHeight - cellHeight * 2) appViewModel.loadNextCatalogPage()
                    }
                    Keys.onReturnPressed: if (currentItem) appViewModel.selectItem(currentItem.itemId)

                    delegate: Item {
                        id: catalogThumb
                        objectName: "catalogCard"
                        required property int index
                        required property string itemId
                        required property string title
                        required property string imageUrl
                        width: catalogGrid.cellWidth
                        height: catalogGrid.cellHeight
                        Rectangle {
                            anchors.fill: parent
                            anchors.margins: 5
                            color: PixelTheme.paper
                            border.color: PixelTheme.ink
                            border.width: appViewModel.selected.id === catalogThumb.itemId ? 3 * page.px : page.px
                            Image {
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.bottom: titleBar.top
                                anchors.margins: 3
                                source: catalogThumb.imageUrl
                                sourceSize: Qt.size(256, 256)
                                fillMode: Image.PreserveAspectCrop
                                asynchronous: true
                                smooth: true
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
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                catalogGrid.currentIndex = catalogThumb.index
                                catalogGrid.forceActiveFocus()
                                appViewModel.selectItem(catalogThumb.itemId)
                            }
                        }
                    }

                    PixelText {
                        anchors.centerIn: parent
                        visible: catalogGrid.count === 0
                        text: appViewModel.ingestionStatus.discovered > 0
                            ? "图片正在进入处理队列…" : "监听目录中尚未发现支持的图片"
                        mono: true
                    }

                    DropArea {
                        id: externalImageDrop
                        objectName: "externalImageDropArea"
                        anchors.fill: parent
                        enabled: page.catalogMode && appViewModel.searchStatus !== "SEARCHING"
                        onDropped: function(drop) {
                            if (drop.hasUrls && drop.urls.length > 0) {
                                if (!page.wideInspectors) page.compactInspectorTab = 1
                                appViewModel.searchExternalFile(drop.urls[0].toString())
                                drop.acceptProposedAction()
                            }
                        }
                        Rectangle {
                            anchors.fill: parent
                            visible: externalImageDrop.containsDrag
                            color: PixelTheme.paper
                            opacity: 0.92
                            border.color: PixelTheme.ink
                            border.width: 3 * page.px
                            PixelText { anchors.centerIn: parent; text: "释放图片开始临时以图搜图"; font.bold: true; mono: true }
                        }
                    }
                }
            }
        }

        InspectorPanel {
            id: themeInspector
            objectName: "themeInspectorPanel"
            Layout.preferredWidth: PixelTheme.inspectorWidth
            Layout.fillHeight: true
            visible: page.wideInspectors || page.compactInspectorTab === 0
            contextLabel: "主题"
            showSimilaritySection: false
        }

        SimilarityPanel {
            id: similarityInspector
            Layout.preferredWidth: PixelTheme.inspectorWidth
            Layout.fillHeight: true
            visible: page.wideInspectors || page.compactInspectorTab === 1
            onResultActivated: if (!page.wideInspectors) page.compactInspectorTab = 0
        }
    }
}

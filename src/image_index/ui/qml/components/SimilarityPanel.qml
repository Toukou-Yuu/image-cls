import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

PixelPanel {
    id: panel
    objectName: "similarityPanel"
    signal resultActivated(string itemId)
    readonly property real px: PixelTheme.hairline(Screen.devicePixelRatio)
    readonly property string statusText: {
        switch (appViewModel.searchStatus) {
        case "SEARCHING": return "正在执行精确向量检索…"
        case "WAITING_FEATURE": return "查询图片正在生成内容向量…"
        case "PAUSED": return "Provider 已暂停；恢复后继续搜索"
        case "ERROR": return "搜索失败；请检查 Provider 和特征状态"
        case "CANCELLED": return "搜索已取消"
        case "EMPTY": return "当前特征空间没有相似图片"
        case "READY": return "精确余弦 Top-K 已完成"
        default: return "选择图片并执行“以此图搜索”"
        }
    }
    color: PixelTheme.paper

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 38
            color: PixelTheme.paper
            border.color: PixelTheme.ink
            border.width: panel.px
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 10
                anchors.rightMargin: 6
                spacing: 6
                PixelText {
                    text: "相似图片"
                    font.pixelSize: PixelTheme.titleSize
                    font.bold: true
                }
                Item { Layout.fillWidth: true }
                PixelText {
                    objectName: "similarityResultCount"
                    text: appViewModel.searchResultCount + " / 50"
                    mono: true
                    font.pixelSize: PixelTheme.microSize
                }
                PixelButton {
                    objectName: "clearImageSearchButton"
                    visible: appViewModel.searchActive
                    text: "清除"
                    iconName: "close"
                    implicitWidth: 68
                    onClicked: appViewModel.clearSearch()
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 142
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
                        text: "相似度"
                        font.pixelSize: PixelTheme.titleSize
                        font.bold: true
                    }
                    PixelText {
                        objectName: "topSimilarityValue"
                        x: parent.width - width
                        text: appViewModel.searchTopSimilarity.toFixed(4) + " (Top-1)"
                        mono: true
                    }
                }
                PixelText {
                    width: parent.width
                    text: panel.statusText
                    mono: true
                    font.pixelSize: PixelTheme.microSize
                    elide: Text.ElideRight
                }
                Row {
                    id: chart
                    objectName: "similarityChart"
                    width: parent.width
                    height: 64
                    spacing: 3
                    readonly property int barCount: Math.min(24, appViewModel.searchResultCount)
                    Repeater {
                        model: appViewModel.searchModel
                        delegate: Rectangle {
                            required property int index
                            required property real similarity
                            readonly property bool included: index < chart.barCount
                            visible: included
                            width: included
                                ? Math.max(3, Math.floor((chart.width - Math.max(0, chart.barCount - 1) * chart.spacing)
                                    / Math.max(1, chart.barCount))) : 0
                            height: included ? Math.max(2, 58 * similarity) : 0
                            y: 62 - height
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

        ListView {
            id: resultList
            objectName: "similarityResultList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: appViewModel.searchModel
            boundsBehavior: Flickable.StopAtBounds
            keyNavigationEnabled: true
            activeFocusOnTab: true
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

            delegate: Rectangle {
                id: resultRow
                objectName: "similarityResultRow"
                required property int index
                required property string itemId
                required property string title
                required property string imageUrl
                required property real similarity
                width: resultList.width
                height: 58
                color: appViewModel.selected.id === itemId ? PixelTheme.ink : PixelTheme.paper
                border.color: PixelTheme.ink
                border.width: panel.px
                Image {
                    id: thumbnail
                    x: 4
                    y: 4
                    width: 50
                    height: 50
                    source: resultRow.imageUrl
                    sourceSize: Qt.size(128, 128)
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    smooth: true
                }
                PixelText {
                    anchors.left: thumbnail.right
                    anchors.right: score.left
                    anchors.leftMargin: 8
                    anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    text: (resultRow.index + 1).toString().padStart(2, "0") + "  " + resultRow.title
                    tone: appViewModel.selected.id === resultRow.itemId ? "inverse" : "normal"
                    mono: true
                    elide: Text.ElideMiddle
                }
                PixelText {
                    id: score
                    anchors.right: parent.right
                    anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    text: resultRow.similarity.toFixed(4)
                    tone: appViewModel.selected.id === resultRow.itemId ? "inverse" : "normal"
                    mono: true
                }
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        appViewModel.selectItem(resultRow.itemId)
                        panel.resultActivated(resultRow.itemId)
                    }
                }
            }

            PixelText {
                anchors.centerIn: parent
                width: Math.max(0, parent.width - 40)
                visible: resultList.count === 0
                text: panel.statusText
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                mono: true
            }
        }
    }
}

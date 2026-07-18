import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    RowLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            Layout.preferredWidth: Math.max(470, parent.width * 0.48)
            Layout.fillHeight: true
            color: PixelTheme.paper
            border.color: PixelTheme.ink
            ColumnLayout {
                anchors.fill: parent
                spacing: 0
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 54
                    color: PixelTheme.ink
                    Text {
                        anchors.left: parent.left
                        anchors.leftMargin: 14
                        anchors.verticalCenter: parent.verticalCenter
                        text: "待确认 / REVIEW QUEUE"
                        color: PixelTheme.paperBright
                        font.family: PixelTheme.monoFont
                        font.pixelSize: PixelTheme.titleSize
                    }
                }
                ListView {
                    id: jobList
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: appViewModel.reviewItems
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Rectangle {
                        id: jobRow
                        required property var modelData
                        required property int index
                        width: jobList.width
                        height: 112
                        color: index % 2 ? PixelTheme.paperDark : PixelTheme.paperBright
                        border.color: PixelTheme.ink
                        border.width: 1
                        RowLayout {
                            anchors.fill: parent
                            anchors.margins: 12
                            ColumnLayout {
                                Layout.fillWidth: true
                                Text {
                                    text: jobRow.modelData.title
                                    color: PixelTheme.ink
                                    font.family: PixelTheme.monoFont
                                    font.pixelSize: PixelTheme.bodySize
                                    font.bold: true
                                }
                                Text {
                                    text: jobRow.modelData.state + "  //  " + jobRow.modelData.error
                                    color: jobRow.modelData.state === "FAILED"
                                        ? PixelTheme.warning : PixelTheme.inkMuted
                                    font.family: PixelTheme.uiFont
                                    font.pixelSize: PixelTheme.smallSize
                                }
                                PixelMeter {
                                    Layout.fillWidth: true
                                    value: jobRow.modelData.progress / 100
                                }
                            }
                            Column {
                                spacing: 6
                                PixelButton {
                                    text: "重试"
                                    enabled: jobRow.modelData.retryable
                                    onClicked: appViewModel.retryJob(jobRow.modelData.id)
                                }
                                PixelButton {
                                    text: "取消"
                                    danger: true
                                    enabled: ["EMPTY", "COMPLETED", "FAILED", "CANCELLED"]
                                        .indexOf(jobRow.modelData.state) < 0
                                    onClicked: appViewModel.cancelJob(jobRow.modelData.id)
                                }
                            }
                        }
                    }
                }
            }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: PixelTheme.paperDark
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 20
                spacing: 14
                Text {
                    text: "任务状态实验台"
                    color: PixelTheme.ink
                    font.family: PixelTheme.uiFont
                    font.pixelSize: 24
                    font.bold: true
                }
                Text {
                    Layout.fillWidth: true
                    text: "阶段 0 的 Fake Worker 会依次通过预处理、标注、Embedding、索引与分类状态。它不读取图片、不连接网络，所有数据库写入都由主进程完成。"
                    color: PixelTheme.inkMuted
                    font.family: PixelTheme.uiFont
                    font.pixelSize: PixelTheme.bodySize
                    wrapMode: Text.Wrap
                    lineHeight: 1.35
                }
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 220
                    color: PixelTheme.ink
                    Text {
                        anchors.fill: parent
                        anchors.margins: 16
                        text: "DISCOVERED\n  ↓\nSTABILIZING → PREPROCESSING\n  ↓\nANNOTATING → EMBEDDING\n  ↓\nINDEXING → CLASSIFIED → COMPLETED"
                        color: PixelTheme.paperBright
                        font.family: PixelTheme.monoFont
                        font.pixelSize: 15
                        lineHeight: 1.25
                    }
                }
                Row {
                    spacing: 8
                    PixelButton {
                        text: "RUN SUCCESS"
                        onClicked: appViewModel.startDemoJob("success")
                    }
                    PixelButton {
                        text: "RUN FAILURE"
                        danger: true
                        onClicked: appViewModel.startDemoJob("failure")
                    }
                }
                Item { Layout.fillHeight: true }
            }
        }
    }
}

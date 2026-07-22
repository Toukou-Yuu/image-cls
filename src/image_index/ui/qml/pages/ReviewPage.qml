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
            Layout.preferredWidth: Math.max(480, parent.width * 0.5)
            Layout.fillHeight: true
            color: PixelTheme.paper
            border.color: PixelTheme.ink
            border.width: page.px
            ColumnLayout {
                anchors.fill: parent
                spacing: 0
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 50
                    color: PixelTheme.ink
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 12
                        PixelText {
                            text: "待确认 / REVIEW QUEUE"
                            tone: "inverse"
                            mono: true
                            font.pixelSize: PixelTheme.titleSize
                            font.bold: true
                        }
                        Item { Layout.fillWidth: true }
                        PixelText {
                            text: appViewModel.reviewItems.length + " RECORDS"
                            tone: "inverse"
                            mono: true
                        }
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
                        height: 108
                        color: PixelTheme.paper
                        border.color: PixelTheme.ink
                        border.width: page.px
                        PixelPattern {
                            anchors.fill: parent
                            visible: jobRow.modelData.state === "FAILED"
                            opacity: 0.08
                            density: 1
                        }
                        RowLayout {
                            anchors.fill: parent
                            anchors.margins: 10
                            ColumnLayout {
                                Layout.fillWidth: true
                                PixelText { text: jobRow.modelData.title; mono: true; font.bold: true }
                                PixelText {
                                    text: jobRow.modelData.state + " // " + jobRow.modelData.error
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                                PixelMeter {
                                    Layout.fillWidth: true
                                    visible: jobRow.modelData.taskType !== "content_analysis"
                                    value: jobRow.modelData.progress / 100
                                    reducedMotion: appViewModel.reducedMotion
                                }
                            }
                            Column {
                                spacing: 5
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
            color: PixelTheme.paper
            border.color: PixelTheme.ink
            border.width: page.px
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 18
                spacing: 12
                PixelText { text: "任务状态实验台"; font.pixelSize: PixelTheme.titleSize; font.bold: true }
                PixelText {
                    Layout.fillWidth: true
                    text: "Fake Worker 演示完整任务生命周期。不会读取图片、连接网络或绕过主进程写数据库。"
                    wrapMode: Text.Wrap
                    lineHeight: 1.2
                }
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 232
                    color: PixelTheme.ink
                    PixelPattern { anchors.fill: parent; foreground: PixelTheme.paper; opacity: 0.09; density: 1 }
                    PixelText {
                        anchors.fill: parent
                        anchors.margins: 16
                        text: "DISCOVERED\n  |\nSTABILIZING -> PREPROCESSING\n  |\nANNOTATING -> EMBEDDING\n  |\nINDEXING -> CLASSIFIED\n  |\nCOMPLETED"
                        tone: "inverse"
                        mono: true
                        font.pixelSize: PixelTheme.titleSize
                        lineHeight: 1.15
                    }
                }
                Row {
                    spacing: 8
                    PixelButton { text: "RUN SUCCESS"; iconName: "terminal"; onClicked: appViewModel.startDemoJob("success") }
                    PixelButton { text: "RUN FAILURE"; danger: true; onClicked: appViewModel.startDemoJob("failure") }
                }
                Item { Layout.fillHeight: true }
            }
        }
    }
}

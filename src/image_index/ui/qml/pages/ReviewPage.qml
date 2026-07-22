import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "../components"

Item {
    id: page
    readonly property real px: PixelTheme.hairline(Screen.devicePixelRatio)

    Rectangle {
        anchors.fill: parent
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
                    PixelText { text: jobList.count + " RECORDS"; tone: "inverse"; mono: true }
                }
            }
            ListView {
                id: jobList
                objectName: "reviewJobList"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: appViewModel.reviewModel
                reuseItems: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                delegate: Rectangle {
                    id: jobRow
                    required property string jobId
                    required property string title
                    required property string state
                    required property int progress
                    required property string error
                    required property bool retryable
                    width: jobList.width
                    height: 108
                    color: PixelTheme.paper
                    border.color: PixelTheme.ink
                    border.width: page.px
                    Loader {
                        anchors.fill: parent
                        active: jobRow.state === "FAILED"
                        sourceComponent: PixelPattern {
                            opacity: 0.08
                            density: 1
                        }
                    }
                    RowLayout {
                        anchors.fill: parent
                        anchors.margins: 10
                        ColumnLayout {
                            Layout.fillWidth: true
                            PixelText { text: jobRow.title; mono: true; font.bold: true }
                            PixelText {
                                text: jobRow.state + " // " + jobRow.error
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                            PixelMeter {
                                Layout.fillWidth: true
                                value: jobRow.progress / 100
                                reducedMotion: appViewModel.reducedMotion
                            }
                        }
                        Column {
                            spacing: 5
                            PixelButton {
                                text: "重试"
                                enabled: jobRow.retryable
                                onClicked: appViewModel.retryJob(jobRow.jobId)
                            }
                            PixelButton {
                                text: "取消"
                                danger: true
                                enabled: ["COMPLETED", "FAILED", "CANCELLED"].indexOf(jobRow.state) < 0
                                onClicked: appViewModel.cancelJob(jobRow.jobId)
                            }
                        }
                    }
                }
                PixelText {
                    anchors.centerIn: parent
                    visible: jobList.count === 0
                    text: "当前没有需要确认或处理的真实任务"
                    mono: true
                }
            }
        }
    }
}

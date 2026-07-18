import QtQuick
import QtQuick.Layouts

PixelPanel {
    id: panel
    property string contextLabel: "内容检查器"
    color: PixelTheme.paperDark

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: PixelTheme.space3
        spacing: PixelTheme.space3

        RowLayout {
            Layout.fillWidth: true
            Text {
                text: panel.contextLabel.toUpperCase()
                color: PixelTheme.ink
                font.family: PixelTheme.monoFont
                font.pixelSize: PixelTheme.smallSize
                font.bold: true
            }
            Item { Layout.fillWidth: true }
            Text {
                text: appViewModel.selected.id || "--"
                color: PixelTheme.inkMuted
                font.family: PixelTheme.monoFont
                font.pixelSize: 10
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 196
            color: PixelTheme.paperBright
            border.color: PixelTheme.ink
            border.width: 2
            Image {
                anchors.fill: parent
                anchors.margins: 4
                source: appViewModel.selected.imageUrl || ""
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                smooth: false
            }
        }

        Text {
            Layout.fillWidth: true
            text: appViewModel.selected.title || "未选择"
            color: PixelTheme.ink
            font.family: PixelTheme.uiFont
            font.pixelSize: PixelTheme.titleSize
            font.bold: true
            wrapMode: Text.Wrap
        }
        Text {
            Layout.fillWidth: true
            text: appViewModel.selected.summary || ""
            color: PixelTheme.inkMuted
            font.family: PixelTheme.uiFont
            font.pixelSize: PixelTheme.bodySize
            lineHeight: 1.25
            wrapMode: Text.Wrap
        }

        Text {
            text: "相似度 / SIMILARITY"
            color: PixelTheme.ink
            font.family: PixelTheme.monoFont
            font.pixelSize: PixelTheme.smallSize
        }
        RowLayout {
            Layout.fillWidth: true
            PixelMeter {
                Layout.fillWidth: true
                value: appViewModel.selected.similarity || 0
            }
            Text {
                text: Math.round((appViewModel.selected.similarity || 0) * 100) + "%"
                color: PixelTheme.ink
                font.family: PixelTheme.monoFont
                font.pixelSize: PixelTheme.bodySize
            }
        }

        Flow {
            Layout.fillWidth: true
            spacing: 6
            Repeater {
                model: appViewModel.selected.tags || []
                delegate: Rectangle {
                    required property var modelData
                    width: tagText.implicitWidth + 12
                    height: 24
                    color: PixelTheme.paperBright
                    border.color: PixelTheme.ink
                    Text {
                        id: tagText
                        anchors.centerIn: parent
                        text: modelData
                        color: PixelTheme.ink
                        font.family: PixelTheme.uiFont
                        font.pixelSize: 11
                    }
                }
            }
        }

        Item { Layout.fillHeight: true }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 46
            color: PixelTheme.ink
            Text {
                anchors.centerIn: parent
                text: appViewModel.selected.source || "DEMO DATA"
                color: PixelTheme.paperBright
                font.family: PixelTheme.monoFont
                font.pixelSize: 11
            }
        }
    }
}

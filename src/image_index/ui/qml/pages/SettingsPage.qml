import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: page
    property int activeTab: 0

    function refreshFields() {
        localeField.text = appViewModel.locale
        reducedCheck.checked = appViewModel.reducedMotion
        remoteCheck.checked = appViewModel.remotePaused
        visionUrl.text = appViewModel.visionBaseUrl
        embeddingUrl.text = appViewModel.embeddingBaseUrl
        rawEditor.text = appViewModel.configYaml
    }

    Component.onCompleted: refreshFields()
    Connections {
        target: appViewModel
        function onConfigChanged() { page.refreshFields() }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 58
            color: PixelTheme.ink
            RowLayout {
                anchors.fill: parent
                anchors.margins: 10
                Text {
                    text: "设置 / CONFIGURATION"
                    color: PixelTheme.paperBright
                    font.family: PixelTheme.monoFont
                    font.pixelSize: PixelTheme.titleSize
                    font.bold: true
                }
                Item { Layout.fillWidth: true }
                PixelButton {
                    text: "常用设置"
                    selected: page.activeTab === 0
                    onClicked: page.activeTab = 0
                }
                PixelButton {
                    text: "高级 YAML"
                    selected: page.activeTab === 1
                    onClicked: page.activeTab = 1
                }
            }
        }

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true

            ScrollView {
                anchors.fill: parent
                visible: page.activeTab === 0
                clip: true
                contentWidth: availableWidth
                ColumnLayout {
                    width: Math.min(900, parent.width - 48)
                    x: 24
                    spacing: 14
                    Item { Layout.preferredHeight: 10 }
                    Text {
                        text: "应用与交互"
                        color: PixelTheme.ink
                        font.family: PixelTheme.uiFont
                        font.pixelSize: 22
                        font.bold: true
                    }
                    Text {
                        text: "标记为 [立即] 的项目保存后热重载；路径和数据库项目需要重启。"
                        color: PixelTheme.inkMuted
                        font.family: PixelTheme.uiFont
                        font.pixelSize: PixelTheme.smallSize
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: "界面语言 [立即]"
                            Layout.preferredWidth: 220
                            color: PixelTheme.ink
                            font.family: PixelTheme.uiFont
                            font.pixelSize: PixelTheme.bodySize
                        }
                        PixelInput {
                            id: localeField
                            objectName: "localeField"
                            Layout.fillWidth: true
                        }
                    }
                    PixelCheckBox {
                        id: reducedCheck
                        text: "减少动态效果 [立即]"
                    }
                    PixelCheckBox {
                        id: remoteCheck
                        text: "暂停全部远程请求 [立即]"
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 2
                        color: PixelTheme.ink
                    }
                    Text {
                        text: "视觉 Provider"
                        color: PixelTheme.ink
                        font.family: PixelTheme.uiFont
                        font.pixelSize: 20
                        font.bold: true
                    }
                    PixelInput {
                        id: visionUrl
                        objectName: "visionUrlField"
                        Layout.fillWidth: true
                        placeholderText: "OpenAI-compatible base URL"
                    }
                    PixelInput {
                        id: visionKey
                        Layout.fillWidth: true
                        placeholderText: "API Key（留空保持原值）"
                        echoMode: TextInput.Password
                    }

                    Text {
                        text: "Embedding Provider"
                        color: PixelTheme.ink
                        font.family: PixelTheme.uiFont
                        font.pixelSize: 20
                        font.bold: true
                    }
                    PixelInput {
                        id: embeddingUrl
                        objectName: "embeddingUrlField"
                        Layout.fillWidth: true
                        placeholderText: "OpenAI-compatible base URL"
                    }
                    PixelInput {
                        id: embeddingKey
                        Layout.fillWidth: true
                        placeholderText: "API Key（留空保持原值）"
                        echoMode: TextInput.Password
                    }
                    Row {
                        spacing: 8
                        PixelButton {
                            objectName: "saveSettingsButton"
                            text: "保存配置"
                            onClicked: appViewModel.saveSettings(
                                localeField.text,
                                reducedCheck.checked,
                                remoteCheck.checked,
                                visionUrl.text,
                                embeddingUrl.text,
                                visionKey.text,
                                embeddingKey.text
                            )
                        }
                        PixelButton {
                            text: "从磁盘重载"
                            onClicked: appViewModel.reloadConfig()
                        }
                    }
                    Item { Layout.preferredHeight: 24 }
                }
            }

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 16
                visible: page.activeTab === 1
                spacing: 10
                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        text: "ADVANCED YAML // 密钥显示为保留占位符"
                        color: PixelTheme.ink
                        font.family: PixelTheme.monoFont
                        font.pixelSize: PixelTheme.bodySize
                        font.bold: true
                    }
                    Item { Layout.fillWidth: true }
                    PixelButton {
                        objectName: "saveYamlButton"
                        text: "校验并保存"
                        onClicked: appViewModel.saveRawConfig(rawEditor.text)
                    }
                }
                TextArea {
                    id: rawEditor
                    objectName: "rawYamlEditor"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    color: PixelTheme.paperBright
                    selectionColor: PixelTheme.paperBright
                    selectedTextColor: PixelTheme.ink
                    font.family: PixelTheme.monoFont
                    font.pixelSize: 13
                    wrapMode: TextEdit.NoWrap
                    background: Rectangle {
                        color: PixelTheme.ink
                        border.color: rawEditor.activeFocus ? PixelTheme.warning : PixelTheme.ink
                        border.width: rawEditor.activeFocus ? 2 : 1
                    }
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: appViewModel.configIssues.length > 0 ? 72 : 0
            visible: height > 0
            color: PixelTheme.warning
            Text {
                anchors.fill: parent
                anchors.margins: 8
                text: appViewModel.configIssues.length > 0
                    ? appViewModel.configIssues[0].field + ": " + appViewModel.configIssues[0].message
                    : ""
                color: PixelTheme.paperBright
                font.family: PixelTheme.monoFont
                font.pixelSize: PixelTheme.smallSize
                wrapMode: Text.Wrap
            }
        }
    }
}

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "../components"

Item {
    id: page
    property int activeTab: 0
    readonly property real px: PixelTheme.hairline(Screen.devicePixelRatio)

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
            Layout.preferredHeight: 54
            color: PixelTheme.ink
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 10
                PixelText {
                    text: "设置 / CONFIGURATION"
                    tone: "inverse"
                    mono: true
                    font.pixelSize: PixelTheme.titleSize
                    font.bold: true
                }
                Item { Layout.fillWidth: true }
                PixelButton { text: "常用设置"; selected: page.activeTab === 0; onClicked: page.activeTab = 0 }
                PixelButton { text: "高级 YAML"; selected: page.activeTab === 1; onClicked: page.activeTab = 1 }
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
                    width: Math.min(940, parent.width - 48)
                    x: 24
                    spacing: 12
                    Item { Layout.preferredHeight: 8 }
                    PixelText { text: "应用与交互"; font.pixelSize: PixelTheme.titleSize; font.bold: true }
                    PixelText { text: "[立即] 保存后热重载 // [重启] 下次启动生效"; mono: true }

                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: page.px; color: PixelTheme.ink }
                    RowLayout {
                        Layout.fillWidth: true
                        PixelText { text: "界面语言 [立即]"; Layout.preferredWidth: 220 }
                        PixelInput { id: localeField; objectName: "localeField"; Layout.fillWidth: true }
                    }
                    PixelCheckBox { id: reducedCheck; text: "减少动态效果 [立即]" }
                    PixelCheckBox { id: remoteCheck; text: "暂停全部远程请求 [立即]" }

                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 2 * page.px; color: PixelTheme.ink }
                    PixelText { text: "视觉 Provider"; font.pixelSize: PixelTheme.titleSize; font.bold: true }
                    PixelText { text: "OPENAI-COMPATIBLE // ACTIVE PROFILE: fake"; mono: true; font.pixelSize: PixelTheme.microSize }
                    PixelInput {
                        id: visionUrl
                        objectName: "visionUrlField"
                        Layout.fillWidth: true
                        placeholderText: "Base URL"
                    }
                    PixelInput {
                        id: visionKey
                        Layout.fillWidth: true
                        placeholderText: "API Key（留空保持原值）"
                        echoMode: TextInput.Password
                    }

                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: page.px; color: PixelTheme.ink }
                    PixelText { text: "Embedding Provider"; font.pixelSize: PixelTheme.titleSize; font.bold: true }
                    PixelText { text: "OPENAI-COMPATIBLE // ACTIVE PROFILE: fake"; mono: true; font.pixelSize: PixelTheme.microSize }
                    PixelInput {
                        id: embeddingUrl
                        objectName: "embeddingUrlField"
                        Layout.fillWidth: true
                        placeholderText: "Base URL"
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
                            iconName: "save"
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
                        PixelButton { text: "从磁盘重载"; onClicked: appViewModel.reloadConfig() }
                    }
                    Item { Layout.preferredHeight: 20 }
                }
            }

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                visible: page.activeTab === 1
                spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    PixelText {
                        text: "ADVANCED YAML // 密钥使用保留占位符"
                        mono: true
                        font.bold: true
                    }
                    Item { Layout.fillWidth: true }
                    PixelButton {
                        objectName: "saveYamlButton"
                        text: "校验并保存"
                        iconName: "save"
                        onClicked: appViewModel.saveRawConfig(rawEditor.text)
                    }
                }
                TextArea {
                    id: rawEditor
                    objectName: "rawYamlEditor"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    color: PixelTheme.paper
                    selectionColor: PixelTheme.paper
                    selectedTextColor: PixelTheme.ink
                    font.family: PixelTheme.monoFont
                    font.pixelSize: PixelTheme.bodySize
                    renderType: Text.NativeRendering
                    wrapMode: TextEdit.NoWrap
                    background: Rectangle {
                        color: PixelTheme.ink
                        border.color: PixelTheme.ink
                        border.width: rawEditor.activeFocus ? 2 * page.px : page.px
                    }
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: appViewModel.configIssues.length > 0 ? 64 : 0
            visible: height > 0
            color: PixelTheme.ink
            PixelPattern { anchors.fill: parent; foreground: PixelTheme.paper; opacity: 0.12; density: 1 }
            PixelText {
                anchors.fill: parent
                anchors.margins: 8
                text: appViewModel.configIssues.length > 0
                    ? "CONFIG ERROR // " + appViewModel.configIssues[0].field
                        + ": " + appViewModel.configIssues[0].message
                    : ""
                tone: "inverse"
                mono: true
                wrapMode: Text.Wrap
            }
        }
    }
}

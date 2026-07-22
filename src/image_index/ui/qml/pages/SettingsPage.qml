import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "../components"

Item {
    id: page
    objectName: "settingsPage"
    property int activeTab: 0
    property string pendingRemoveRootId: ""
    property bool promptDirty: false
    property bool promptInitialized: false
    readonly property real px: PixelTheme.hairline(Screen.devicePixelRatio)

    function refreshFields() {
        localeField.text = appViewModel.locale
        reducedCheck.checked = appViewModel.reducedMotion
        remoteCheck.checked = appViewModel.remotePaused
        visionUrl.text = appViewModel.visionBaseUrl
        visionModel.text = appViewModel.visionModel
        embeddingUrl.text = appViewModel.embeddingBaseUrl
        embeddingModel.text = appViewModel.embeddingModel
        rawEditor.text = appViewModel.configYaml
        if (!page.promptDirty) {
            promptEditor.text = appViewModel.contentPrompt
            page.promptDirty = false
        }
    }

    Component.onCompleted: {
        refreshFields()
        page.promptInitialized = true
    }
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
                PixelButton { text: "内容提示词"; selected: page.activeTab === 2; onClicked: page.activeTab = 2 }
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
                    PixelText {
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        text: "隐私提示：视觉 Provider 会接收预处理副本；Embedding Provider 会接收普通静态原图，GIF 与超长图会发送抽帧或切片。当前默认地址仅绑定本机。"
                        mono: true
                        font.pixelSize: PixelTheme.microSize
                    }

                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 2 * page.px; color: PixelTheme.ink }
                    RowLayout {
                        Layout.fillWidth: true
                        PixelText { text: "图库目录"; font.pixelSize: PixelTheme.titleSize; font.bold: true }
                        Item { Layout.fillWidth: true }
                        PixelText {
                            text: "ROOTS " + appViewModel.ingestionStatus.onlineRoots
                                + "/" + appViewModel.ingestionStatus.roots
                                + "  FILES " + appViewModel.ingestionStatus.discovered
                                + "  READY " + appViewModel.ingestionStatus.readyLocations
                                + "  QUEUE " + appViewModel.ingestionStatus.retryPending
                                + "  PREP " + appViewModel.ingestionStatus.preprocessing
                            mono: true
                            font.pixelSize: PixelTheme.microSize
                        }
                        PixelButton {
                            objectName: "addWatchRootButton"
                            text: "添加目录"
                            iconName: "folder"
                            onClicked: appViewModel.chooseWatchRoot()
                        }
                    }
                    PixelText {
                        text: "添加后立即递归扫描；暂停或移除不会修改、移动或删除原始图片。"
                    }
                    Repeater {
                        model: appViewModel.watchRoots
                        delegate: Rectangle {
                            id: rootRow
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredHeight: rootRow.modelData.statusMessage.length > 0 ? 72 : 58
                            color: PixelTheme.paper
                            border.color: PixelTheme.ink
                            border.width: page.px
                            RowLayout {
                                anchors.fill: parent
                                anchors.margins: 7
                                spacing: 8
                                PixelCheckBox {
                                    checked: rootRow.modelData.enabled
                                    text: checked ? "监听" : "暂停"
                                    onToggled: appViewModel.setWatchRootEnabled(
                                        rootRow.modelData.id, checked
                                    )
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    PixelText {
                                        Layout.fillWidth: true
                                        text: rootRow.modelData.path
                                        mono: true
                                        elide: Text.ElideMiddle
                                    }
                                    PixelText {
                                        text: rootRow.modelData.status
                                            + " // RECURSIVE // NO LINKS"
                                        mono: true
                                        font.pixelSize: PixelTheme.microSize
                                    }
                                    PixelText {
                                        visible: rootRow.modelData.statusMessage.length > 0
                                        text: rootRow.modelData.statusMessage
                                        mono: true
                                        font.pixelSize: PixelTheme.microSize
                                        elide: Text.ElideRight
                                    }
                                }
                                PixelButton {
                                    text: "重扫"
                                    onClicked: appViewModel.rescanWatchRoot(rootRow.modelData.id)
                                }
                                PixelButton {
                                    text: "移除"
                                    danger: true
                                    onClicked: {
                                        page.pendingRemoveRootId = rootRow.modelData.id
                                        confirmRemove.open()
                                    }
                                }
                            }
                        }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: appViewModel.watchRoots.length === 0 ? 48 : 0
                        visible: height > 0
                        color: PixelTheme.paper
                        border.color: PixelTheme.ink
                        border.width: page.px
                        PixelText {
                            anchors.centerIn: parent
                            text: "尚未配置图库 // 请添加本地图片目录"
                            mono: true
                        }
                    }

                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 2 * page.px; color: PixelTheme.ink }
                    PixelText { text: "视觉 Provider"; font.pixelSize: PixelTheme.titleSize; font.bold: true }
                    PixelText { text: "OPENAI-COMPATIBLE // VISION"; mono: true; font.pixelSize: PixelTheme.microSize }
                    PixelInput {
                        id: visionUrl
                        objectName: "visionUrlField"
                        Layout.fillWidth: true
                        placeholderText: "Base URL"
                    }
                    PixelInput {
                        id: visionModel
                        objectName: "visionModelField"
                        Layout.fillWidth: true
                        placeholderText: "模型名称"
                    }
                    PixelText {
                        Layout.fillWidth: true
                        text: "填写 /models 中的模型名称；服务返回绝对路径时会自动按文件名匹配。更换后会创建新的内容标注空间。"
                        wrapMode: Text.Wrap
                        mono: true
                        font.pixelSize: PixelTheme.microSize
                    }
                    PixelInput {
                        id: visionKey
                        Layout.fillWidth: true
                        placeholderText: "API Key（留空保持原值）"
                        echoMode: TextInput.Password
                    }

                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: page.px; color: PixelTheme.ink }
                    PixelText { text: "Embedding Provider"; font.pixelSize: PixelTheme.titleSize; font.bold: true }
                    PixelText { text: "OPENAI-COMPATIBLE // EMBEDDING"; mono: true; font.pixelSize: PixelTheme.microSize }
                    PixelInput {
                        id: embeddingUrl
                        objectName: "embeddingUrlField"
                        Layout.fillWidth: true
                        placeholderText: "Base URL"
                    }
                    PixelInput {
                        id: embeddingModel
                        objectName: "embeddingModelField"
                        Layout.fillWidth: true
                        placeholderText: "模型名称"
                    }
                    PixelText {
                        Layout.fillWidth: true
                        text: "更换 Embedding 模型会创建新的向量空间，并重新生成向量与搜索索引。"
                        wrapMode: Text.Wrap
                        mono: true
                        font.pixelSize: PixelTheme.microSize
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
                                visionModel.text,
                                embeddingUrl.text,
                                embeddingModel.text,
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

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                visible: page.activeTab === 2
                spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        PixelText {
                            text: "内容分析提示词 / CONTENT PROMPT"
                            mono: true
                            font.bold: true
                        }
                        PixelText {
                            text: appViewModel.contentPromptVersion
                                + " // SHA256 " + appViewModel.contentPromptFingerprint
                            mono: true
                            font.pixelSize: PixelTheme.microSize
                        }
                    }
                    PixelText {
                        text: promptEditor.length + "/" + appViewModel.contentPromptMaxLength
                        mono: true
                    }
                    PixelButton {
                        objectName: "discardPromptButton"
                        text: "放弃修改"
                        enabled: page.promptDirty
                        onClicked: {
                            promptEditor.text = appViewModel.contentPrompt
                            page.promptDirty = false
                        }
                    }
                    PixelButton {
                        objectName: "savePromptButton"
                        text: "确定保存提示词"
                        iconName: "save"
                        danger: true
                        enabled: page.promptDirty
                            && promptEditor.text.trim().length >= 64
                            && promptEditor.text.trim().length <= appViewModel.contentPromptMaxLength
                        onClicked: confirmPromptSave.open()
                    }
                }
                PixelText {
                    Layout.fillWidth: true
                    text: "提示词语义变化会创建新的内容标注空间；Embedding 与原图不会重新生成。"
                    wrapMode: Text.Wrap
                    mono: true
                    font.pixelSize: PixelTheme.microSize
                }
                ScrollView {
                    id: promptScrollView
                    objectName: "contentPromptScrollView"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                    ScrollBar.vertical.policy: ScrollBar.AsNeeded
                    background: Rectangle {
                        color: PixelTheme.ink
                        border.color: PixelTheme.ink
                        border.width: promptEditor.activeFocus ? 2 * page.px : page.px
                    }

                    TextArea {
                        id: promptEditor
                        objectName: "contentPromptEditor"
                        width: promptScrollView.availableWidth
                        color: PixelTheme.paper
                        selectionColor: PixelTheme.paper
                        selectedTextColor: PixelTheme.ink
                        font.family: PixelTheme.monoFont
                        font.pixelSize: PixelTheme.bodySize
                        renderType: Text.NativeRendering
                        wrapMode: TextEdit.Wrap
                        persistentSelection: true
                        selectByMouse: true
                        background: null
                        onTextChanged: {
                            if (page.promptInitialized)
                                page.promptDirty = text.replace(/\r\n/g, "\n").replace(/\r/g, "\n").trim()
                                    !== appViewModel.contentPrompt
                        }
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

    Popup {
        id: confirmRemove
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 430
        height: 150
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape
        background: Rectangle {
            color: PixelTheme.paper
            border.color: PixelTheme.ink
            border.width: 2 * page.px
        }
        contentItem: ColumnLayout {
            anchors.fill: parent
            anchors.margins: 14
            PixelText { text: "停止监听这个目录？"; font.pixelSize: PixelTheme.titleSize; font.bold: true }
            PixelText {
                Layout.fillWidth: true
                text: "只移除监听配置；原图、缓存和历史记录均不会删除。"
                wrapMode: Text.Wrap
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                PixelButton { text: "取消"; onClicked: confirmRemove.close() }
                PixelButton {
                    text: "确认移除"
                    danger: true
                    onClicked: {
                        appViewModel.removeWatchRoot(page.pendingRemoveRootId)
                        confirmRemove.close()
                    }
                }
            }
        }
    }

    Popup {
        id: confirmPromptSave
        objectName: "confirmPromptSave"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 590
        height: appViewModel.remotePaused ? 245 : 220
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape
        background: Rectangle {
            color: PixelTheme.paper
            border.color: PixelTheme.ink
            border.width: 2 * page.px
        }
        contentItem: ColumnLayout {
            anchors.fill: parent
            anchors.margins: 14
            spacing: 10
            PixelText {
                text: "保存并重新索引内容？"
                font.pixelSize: PixelTheme.titleSize
                font.bold: true
            }
            PixelText {
                objectName: "promptSaveWarningText"
                Layout.fillWidth: true
                text: "保存提示词后，将为当前图库的 "
                    + appViewModel.ingestionStatus.uniqueImages
                    + " 张图片创建新的内容标注版本，并重新向视觉 LLM 请求内容分析。"
                    + "现有 Embedding 不会重新生成，旧版标注不会删除；处理过程可以暂停和恢复。"
                wrapMode: Text.Wrap
            }
            PixelText {
                Layout.fillWidth: true
                visible: appViewModel.remotePaused
                text: "当前 Provider 请求已暂停，新任务将在恢复后开始。"
                wrapMode: Text.Wrap
                font.bold: true
            }
            Item { Layout.fillHeight: true }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                PixelButton {
                    objectName: "cancelPromptSaveButton"
                    text: "取消"
                    onClicked: confirmPromptSave.close()
                }
                PixelButton {
                    objectName: "confirmSavePromptButton"
                    text: "确定保存提示词"
                    danger: true
                    onClicked: {
                        if (appViewModel.saveContentPrompt(promptEditor.text)) {
                            promptEditor.text = appViewModel.contentPrompt
                            page.promptDirty = false
                            confirmPromptSave.close()
                        }
                    }
                }
            }
        }
    }
}

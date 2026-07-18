import QtQuick
import QtQuick.Controls
import QtQuick.Window

Button {
    id: control
    property bool selected: false
    property bool danger: false
    property string hint: ""
    property string iconName: ""

    implicitWidth: Math.max(72, contentRow.implicitWidth + 20)
    implicitHeight: 32
    hoverEnabled: true
    activeFocusOnTab: true
    leftPadding: 10
    rightPadding: 10

    background: Rectangle {
        id: plate
        y: control.down && !appViewModel.reducedMotion
            ? PixelTheme.hairline(Screen.devicePixelRatio) : 0
        color: control.down || control.selected ? PixelTheme.ink : PixelTheme.paper
        border.color: PixelTheme.ink
        border.width: control.activeFocus
            ? 2 * PixelTheme.hairline(Screen.devicePixelRatio)
            : PixelTheme.hairline(Screen.devicePixelRatio)

        // Danger is a pattern, not a third colour.
        PixelPattern {
            anchors.fill: parent
            visible: control.danger && !control.down && !control.selected
            opacity: 0.16
            density: 1
        }
    }

    contentItem: Row {
        id: contentRow
        spacing: control.iconName.length > 0 ? 6 : 0
        PixelIcon {
            visible: control.iconName.length > 0
            width: visible ? 16 : 0
            height: 16
            name: control.iconName
            foreground: control.down || control.selected ? PixelTheme.paper : PixelTheme.ink
            anchors.verticalCenter: parent.verticalCenter
        }
        PixelText {
            text: control.text
            tone: control.down || control.selected ? "inverse" : "normal"
            font.bold: control.selected
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    ToolTip.visible: hovered && hint.length > 0
    ToolTip.text: hint
    ToolTip.delay: 450
}

import QtQuick
import QtQuick.Controls

Button {
    id: control
    property bool selected: false
    property bool danger: false
    property string hint: ""

    implicitWidth: Math.max(88, contentItem.implicitWidth + 24)
    implicitHeight: 34
    hoverEnabled: true
    activeFocusOnTab: true
    leftPadding: 12
    rightPadding: 12

    background: Rectangle {
        id: plate
        y: control.down && !appViewModel.reducedMotion ? 1 : 0
        color: control.down || control.selected
            ? PixelTheme.ink
            : control.hovered ? PixelTheme.paperBright : PixelTheme.paper
        border.color: control.activeFocus ? PixelTheme.warning : PixelTheme.ink
        border.width: control.activeFocus ? PixelTheme.borderStrong : PixelTheme.border
    }

    contentItem: Text {
        text: control.text
        color: control.down || control.selected ? PixelTheme.paperBright
            : control.danger ? PixelTheme.warning : PixelTheme.ink
        font.family: PixelTheme.uiFont
        font.pixelSize: PixelTheme.bodySize
        font.bold: control.selected
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    ToolTip.visible: hovered && hint.length > 0
    ToolTip.text: hint
    ToolTip.delay: 450
}

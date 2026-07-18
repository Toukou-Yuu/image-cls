import QtQuick
import QtQuick.Controls

CheckBox {
    id: control
    spacing: 8
    activeFocusOnTab: true
    indicator: Rectangle {
        implicitWidth: 20
        implicitHeight: 20
        x: control.leftPadding
        y: parent.height / 2 - height / 2
        color: control.checked ? PixelTheme.ink : PixelTheme.paperBright
        border.color: control.activeFocus ? PixelTheme.warning : PixelTheme.ink
        border.width: control.activeFocus ? 2 : 1
        Text {
            anchors.centerIn: parent
            text: control.checked ? "×" : ""
            color: PixelTheme.paperBright
            font.family: PixelTheme.monoFont
            font.pixelSize: 18
        }
    }
    contentItem: Text {
        leftPadding: control.indicator.width + control.spacing
        text: control.text
        color: PixelTheme.ink
        font.family: PixelTheme.uiFont
        font.pixelSize: PixelTheme.bodySize
        verticalAlignment: Text.AlignVCenter
    }
}

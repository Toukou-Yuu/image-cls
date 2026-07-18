import QtQuick
import QtQuick.Controls

TextField {
    id: control
    implicitHeight: 36
    color: PixelTheme.ink
    selectionColor: PixelTheme.ink
    selectedTextColor: PixelTheme.paperBright
    placeholderTextColor: PixelTheme.inkMuted
    font.family: PixelTheme.uiFont
    font.pixelSize: PixelTheme.bodySize
    leftPadding: 10
    rightPadding: 10
    background: Rectangle {
        color: PixelTheme.paperBright
        border.color: control.activeFocus ? PixelTheme.warning : PixelTheme.ink
        border.width: control.activeFocus ? 2 : 1
    }
}

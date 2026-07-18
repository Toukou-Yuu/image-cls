import QtQuick
import QtQuick.Controls
import QtQuick.Window

TextField {
    id: control
    implicitHeight: 34
    color: PixelTheme.ink
    selectionColor: PixelTheme.ink
    selectedTextColor: PixelTheme.paper
    placeholderTextColor: PixelTheme.ink
    font.family: PixelTheme.uiFont
    font.pixelSize: PixelTheme.bodySize
    renderType: Text.NativeRendering
    leftPadding: 9
    rightPadding: 9
    background: Rectangle {
        color: PixelTheme.paper
        border.color: PixelTheme.ink
        border.width: control.activeFocus
            ? 2 * PixelTheme.hairline(Screen.devicePixelRatio)
            : PixelTheme.hairline(Screen.devicePixelRatio)
    }
}

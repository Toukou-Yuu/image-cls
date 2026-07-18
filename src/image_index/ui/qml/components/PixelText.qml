import QtQuick

Text {
    id: control
    property bool mono: false
    property string tone: "normal"
    color: tone === "inverse" ? PixelTheme.paper : PixelTheme.ink
    font.family: mono ? PixelTheme.monoFont : PixelTheme.uiFont
    font.pixelSize: PixelTheme.bodySize
    renderType: Text.NativeRendering
    antialiasing: false
}

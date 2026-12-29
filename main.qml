import QtQuick 2.6
import Sailfish.Silica 1.0
import Nemo.Configuration 1.0

Page {
    allowedOrientations: Orientation.All

    ConfigurationGroup {
        id: settings
        path: "/apps/spotify-connect-volume-buttons"
        property int steps: 1
        property bool directForwarding: false
    }

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: content.height + Theme.paddingLarge

        Column {
            id: content
            width: parent.width
            spacing: Theme.paddingMedium

            PageHeader { title: "Spotify Connect volume buttons" }

            Slider {
                width: parent.width
                label: "Volume steps per press"
                minimumValue: 1
                maximumValue: 5
                stepSize: 1
                value: Math.max(1, Math.min(5, settings.steps))
                valueText: Math.round(value).toString()
                onDownChanged: {
                    if (!down)
                        settings.steps = Math.round(value)
                }
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * x
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fontSizeSmall
                color: Theme.secondaryColor
                text: "Start with 1 for small adjustments. Rapid taps may be skipped while a request is in progress. Hold for repeated changes."
            }

            TextSwitch {
                text: "Always send volume keys to Spotify"
                description: "Use when Connect is missed after a restart. While Spotify is open, it also handles local playback. Turn off to restore automatic detection."
                automaticCheck: false
                checked: settings.directForwarding
                onClicked: settings.directForwarding = !checked
            }

            SectionHeader {
                text: "About"
            }

            DetailItem {
                label: "Version"
                value: "0.4.4"
            }

            DetailItem {
                label: "Author"
                value: "Emiel van Toor"
            }

            DetailItem {
                label: "Sailfish OS"
                value: "5.2.0.23"
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * x
                wrapMode: Text.Wrap
                color: Theme.secondaryColor
                font.pixelSize: Theme.fontSizeSmall
                text: "AI helped write code for this patch under human direction."
            }
        }

        VerticalScrollDecorator {}
    }
}

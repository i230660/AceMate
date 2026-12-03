// Metro bundles the app's code and files. This makes sure it accepts .ogg sound files.
const { getDefaultConfig } = require('expo/metro-config');

const config = getDefaultConfig(__dirname);
if (!config.resolver.assetExts.includes('ogg')) config.resolver.assetExts.push('ogg');

module.exports = config;

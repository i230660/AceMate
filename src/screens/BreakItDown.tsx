import React, { useEffect, useState } from 'react';
import { Alert, Image, Platform, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import * as DocumentPicker from 'expo-document-picker';
import { File, Paths } from 'expo-file-system';
import * as ImagePicker from 'expo-image-picker';
import { useNavigation, useRoute } from '@react-navigation/native';
import Animated, {
  FadeIn, FadeInDown, FadeOut, LinearTransition,
  useAnimatedStyle, useSharedValue, withDelay, withTiming,
} from 'react-native-reanimated';
import { Screen } from '../components/Screen';
import { SegmentedTabs } from '../components/SegmentedTabs';
import { PrimaryButton, BackButton } from '../components/Buttons';
import { BottomNav } from '../components/BottomNav';
import { Tappable } from '../components/Tappable';
import { Icon, IconName } from '../components/Icon';
import { art } from '../components/art';
import { BREAKDOWN_PROGRESS } from '../motion/flow';
import { rEasing, useTypewriter } from '../motion/hooks';
import { breakDown } from '../api';
import { useApp, useTint, type Upload } from '../state';
import { colors, radii, space, type, designType } from '../theme';
import { scaled } from '../scale';

// Upload type tabs
const TABS = ['Photo', 'PDF', 'Paste Text'] as const;
type Tab = typeof TABS[number];

// Icon and hint text for each tab's upload area
const DROPZONE: Record<Tab, { icon: IconName; hint: string }> = {
  Photo: { icon: 'camera', hint: 'Supports JPG, PNG, WEBP' },
  PDF: { icon: 'file', hint: 'Up to 100 pages' },
  'Paste Text': { icon: 'type', hint: '' },
};

// Opens the camera or photo library and returns the chosen photo as an upload
async function pickPhoto(camera: boolean): Promise<Upload | null> {
  const permission = camera
    ? await ImagePicker.requestCameraPermissionsAsync()
    : await ImagePicker.requestMediaLibraryPermissionsAsync();
  if (!permission.granted) {
    Alert.alert('Access needed', `Enable ${camera ? 'camera' : 'photo library'} access in Settings.`);
    return null;
  }
  const result = camera
    ? await ImagePicker.launchCameraAsync({ quality: 0.85 })
    : await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 0.85 });
  if (result.canceled || !result.assets?.length) return null;
  const asset = result.assets[0];
  return { name: asset.fileName ?? `photo-${Date.now()}.jpg`, kind: 'Photo', uri: asset.uri };
}

// Asks camera or library (library only on web, which has no Alert buttons), then adds the photo
function choosePhoto(onAdd: (u: Upload) => void) {
  const pick = (camera: boolean) => pickPhoto(camera).then((u) => u && onAdd(u));
  if (Platform.OS === 'web') { pick(false); return; }
  Alert.alert('Add a photo', 'Choose where to get the image from.', [
    { text: 'Take Photo', onPress: () => pick(true) },
    { text: 'Choose from Library', onPress: () => pick(false) },
    { text: 'Cancel', style: 'cancel' },
  ]);
}

// Opens the file picker for a PDF and adds it. On phones the PDF is copied into the app's cache,
// because expo-file-system can only read files the app owns (a picked file elsewhere fails with
// "missing read permission" when it is uploaded).
async function choosePdf(onAdd: (u: Upload) => void) {
  const withSuffix = (n: string) => (/\.pdf$/i.test(n) ? n : `${n}.pdf`); // the backend picks the PDF reader by suffix
  if (Platform.OS === 'web') {
    const result = await DocumentPicker.getDocumentAsync({ type: 'application/pdf' });
    if (result.canceled || !result.assets?.length) return;
    onAdd({ name: withSuffix(result.assets[0].name), kind: 'PDF', uri: result.assets[0].uri });
    return;
  }
  const picked = await File.pickFileAsync({ mimeTypes: 'application/pdf' });
  if (picked.canceled) return;
  const name = withSuffix(picked.result.name);
  const copy = new File(Paths.cache, `${Date.now()}-${name}`);
  await picked.result.copy(copy);
  onAdd({ name, kind: 'PDF', uri: copy.uri });
}

// Shortens pasted text to its first 42 characters for the list
const excerpt = (s: string) => (s.length > 42 ? `${s.slice(0, 42).trimEnd()}…` : s);

// Break It Down: upload homework (saved in shared state) with optional deadlines
export function BreakItDown() {
  const nav = useNavigation<any>();
  const { items, addItem, removeItem, setDue } = useApp();
  return (
    <UploadScreen
      title="Break It Down" subtitle="Add your homework and we’ll turn it into easy steps." cta="Break It Down"
      items={items} onAdd={addItem} onRemove={removeItem} onDue={setDue} onSubmit={() => nav.navigate('BreakingDown')}
    />
  );
}

// Upload screen shared by Break It Down and Take a Quiz
export function UploadScreen({
  title, subtitle, cta, items, onAdd, onSubmit, onDue, onRemove,
}: {
  title: string; subtitle: string; cta: string; items: Upload[];
  onAdd: (u: Upload) => void; onSubmit: () => void;
  onRemove: (index: number) => void;
  // when given, each item gets an "Add details" deadline row
  onDue?: (index: number, due: string) => void;
}) {
  const nav = useNavigation<any>();
  const route = useRoute<any>();
  const tint = useTint();
  const [tab, setTab] = useState<Tab>('Photo');
  const [expanded, setExpanded] = useState<number | null>(null);
  const [draft, setDraft] = useState('');

  // save the date chosen in the date picker to the open item
  const picked = route.params?.picked;
  useEffect(() => {
    if (picked && expanded !== null && onDue) {
      onDue(expanded, picked);
      nav.setParams({ picked: undefined });
    }
  }, [picked]);

  const zone = DROPZONE[tab];

  return (
    <Screen tint={tint} padded={false}>
      <View style={styles.top}>
        <BackButton onPress={() => nav.navigate('Home')} />
      </View>

      <ScrollView contentContainerStyle={styles.body} showsVerticalScrollIndicator={false}>
        <Text style={type.h1}>{title}</Text>
        <Text style={[type.sub, { marginTop: 6, marginBottom: 18 }]}>{subtitle}</Text>

        <SegmentedTabs options={TABS} value={tab} onChange={setTab} />

        {tab === 'Paste Text' ? (
          <Animated.View entering={FadeIn.duration(300)} style={styles.paste}>
            <TextInput
              value={draft} onChangeText={setDraft} multiline
              placeholder="Paste your notes or course content here..."
              placeholderTextColor={colors.textMuted} style={styles.pasteInput}
            />
            {!!draft && (
              <Animated.View entering={FadeInDown.duration(240)} style={{ alignSelf: 'flex-end' }}>
                <PrimaryButton label="Add" trailing="arrow-right" style={styles.addBtn}
                  onPress={() => { onAdd({ name: excerpt(draft.trim()), kind: tab, text: draft.trim() }); setDraft(''); }} />
              </Animated.View>
            )}
          </Animated.View>
        ) : (
          <Animated.View entering={FadeIn.duration(300)}>
            <Tappable style={styles.drop} onPress={() => (tab === 'PDF' ? choosePdf(onAdd) : choosePhoto(onAdd))}>
              <View style={styles.dropIcon}><Icon name={zone.icon} size={22} color={colors.white} /></View>
              <Text style={[type.body, { marginTop: 12, fontWeight: '600' }]}>
                {tab === 'PDF' ? 'Tap to choose a PDF' : 'Tap to take or choose a photo'}
              </Text>
              <Text style={[type.cap, { marginTop: 4 }]}>{zone.hint}</Text>
            </Tappable>
          </Animated.View>
        )}

        {items.length > 0 && (
          <Text style={[type.cap, styles.addedCap]}>
            {`ADDED · ${items.length} ITEM${items.length > 1 ? 'S' : ''}`}
          </Text>
        )}

        {items.map((it, i) => (
          <Animated.View key={i} layout={LinearTransition.duration(300)}
            entering={FadeInDown.duration(300)} style={styles.item}>
            <View style={styles.itemRow}>
              <View style={styles.itemIcon}>
                <Icon name={it.kind === 'Photo' ? 'camera' : it.kind === 'PDF' ? 'file' : 'type'}
                  size={16} color={colors.white} />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={[type.body, { fontWeight: '600' }]} numberOfLines={1}>{it.name}</Text>
                {!!it.due && (
                  <View style={styles.dueRow}>
                    <Icon name="calendar" size={11} color={colors.textMuted} />
                    <Text style={type.cap}>{`Due ${it.due}`}</Text>
                  </View>
                )}
              </View>
              {onDue && (
                <Tappable onPress={() => setExpanded(expanded === i ? null : i)} style={styles.detailsBtn}>
                  <Text style={[type.cap, { color: colors.primary, fontWeight: '600' }]}>Add details</Text>
                  <Icon name={expanded === i ? 'chevron-up' : 'chevron-down'} size={13} color={colors.primary} />
                </Tappable>
              )}
              <Tappable onPress={() => { setExpanded(null); onRemove(i); }} style={styles.removeBtn}
                accessibilityLabel={`Remove ${it.name}`}>
                <Icon name="x" size={15} color={colors.textMuted} />
              </Tappable>
            </View>

            {expanded === i && (
              <Animated.View entering={FadeInDown.duration(240)} exiting={FadeOut.duration(160)}>
                <Tappable style={styles.deadline}
                  onPress={() => { setExpanded(i); nav.navigate('DatePicker', { index: i }); }}>
                  <Icon name="calendar" size={14} color={colors.textMuted} />
                  <Text style={[type.body, { flex: 1, fontSize: 13, color: it.due ? colors.text : colors.textMuted }]}>
                    {it.due ?? 'Deadline - Fri, sep 4'}
                  </Text>
                  {!!it.due && <Icon name="x" size={14} color={colors.textMuted} />}
                </Tappable>
              </Animated.View>
            )}
          </Animated.View>
        ))}
      </ScrollView>

      <View style={{ paddingHorizontal: space.xl, paddingBottom: 10 }}>
        <PrimaryButton label={cta} trailing="arrow-right" disabled={items.length === 0} onPress={onSubmit} />
      </View>
      <BottomNav />
    </Screen>
  );
}

// Calendar overlay; tapping a day sends it back to Break It Down
export function DatePicker({ route }: any) {
  const nav = useNavigation<any>();
  const [month, setMonth] = useState(8); // September
  const [year] = useState(2026);
  const [day, setDay] = useState(4);
  const names = ['January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December'];
  const first = new Date(year, month, 1).getDay();
  const days = new Date(year, month + 1, 0).getDate();
  const cells = [...Array(first).fill(null), ...Array.from({ length: days }, (_, i) => i + 1)];

  const confirm = (d: number) => {
    setDay(d);
    const label = `${['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][new Date(year, month, d).getDay()]}, ${names[month].slice(0, 3)} ${d}`;
    nav.navigate({ name: 'BreakItDown', params: { picked: label }, merge: true });
  };

  return (
    <View style={styles.overlayRoot}>
      <Animated.View entering={FadeIn.duration(300)} style={styles.scrim} />
      <View style={styles.sheet}>
        <View style={styles.sheetHead}>
          <View style={styles.sheetTag}>
            <Icon name="calendar" size={14} color={colors.white} />
            <Text style={styles.sheetTagText}>PICK A DATE</Text>
          </View>
          <View style={{ flex: 1 }} />
          <Tappable onPress={() => nav.goBack()} style={styles.close}>
            <Icon name="x" size={14} color={colors.textMuted} />
          </Tappable>
        </View>

        <View style={styles.monthRow}>
          <Tappable onPress={() => setMonth((m) => (m + 11) % 12)} style={styles.arrow}>
            <Icon name="chevron-left" size={16} color={colors.text} />
          </Tappable>
          <Text style={[type.h3, { flex: 1, textAlign: 'center' }]}>
            {names[month]} <Text style={{ color: colors.textMuted, fontWeight: '400' }}>{year}</Text>
          </Text>
          <Tappable onPress={() => setMonth((m) => (m + 1) % 12)} style={styles.arrow}>
            <Icon name="chevron-right" size={16} color={colors.text} />
          </Tappable>
        </View>

        <View style={styles.week}>
          {['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'].map((d) => (
            <Text key={d} style={[type.cap, styles.cell]}>{d}</Text>
          ))}
        </View>
        <View style={styles.grid}>
          {cells.map((d, i) => (
            <Tappable key={i} disabled={!d} onPress={() => d && confirm(d)}
              style={[styles.cell, styles.dayCell, d === day && styles.dayOn]}>
              <Text style={[type.body, { fontSize: 13 }, !d && { opacity: 0 }, d === day && { fontWeight: '700' }]}>
                {d ?? ''}
              </Text>
            </Tappable>
          ))}
        </View>
      </View>
    </View>
  );
}

// Loading screen: sends the uploads to the backend, then moves to Your Tasks with one level per chunk
export function BreakingDown() {
  const nav = useNavigation<any>();
  const { items, startJourney } = useApp();
  const [error, setError] = useState<string | null>(null);
  const p = useSharedValue(0);
  const caption = useTypewriter('Breaking it down...', 0.05);

  useEffect(() => {
    let cancelled = false;
    Promise.all(items.map(breakDown))
      .then((results) => {
        if (cancelled) return;
        const chunks = results.flat();
        if (!chunks.length) throw new Error('No study steps could be made from that.');
        nav.navigate('YourTasks');
        startJourney(chunks.map((c, i) => ({
          n: i + 1, title: c.title, content: c.content, doneWhen: c.done_when || undefined,
          summary: c.summary || undefined,
          external: c.external || undefined, example: c.example || undefined,
          minutes: Math.max(1, Math.round(c.estimated_minutes)),
        })));
      })
      .catch((e) => { if (!cancelled) setError(e?.message ?? 'Something went wrong.'); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    p.value = withDelay(
      BREAKDOWN_PROGRESS.delay * 1000,
      withTiming(1, { duration: BREAKDOWN_PROGRESS.duration * 1000, easing: rEasing('GENTLE') }),
    );
  }, []);
  const bar = useAnimatedStyle(() => ({ width: `${p.value * 100}%` }));

  if (error) {
    return (
      <Screen>
        <View style={styles.loading}>
          <Text style={type.h3}>Couldn’t break it down</Text>
          <Text style={[type.sub, { marginTop: 8, marginBottom: 26, textAlign: 'center' }]}>{error}</Text>
          <PrimaryButton label="Go back" onPress={() => nav.goBack()} />
        </View>
      </Screen>
    );
  }

  return (
    <Screen>
      <View style={styles.loading}>
        <Image source={art.brain} style={styles.loadBrain} resizeMode="contain" tintColor={colors.primary} />
        <View style={styles.progressTrack}>
          <Animated.View style={[styles.progressFill, bar]} />
        </View>
        <Text style={[type.h3, { marginTop: 26 }]}>{caption}</Text>
        <Text style={[type.sub, { marginTop: 8, textAlign: 'center' }]}>
          {'Homework to mini-missions.\nLoading...'}
        </Text>
      </View>
    </Screen>
  );
}

const styles = scaled({
  removeBtn: { width: 32, height: 32, alignItems: 'center', justifyContent: 'center', marginLeft: 2 },
  top: { paddingHorizontal: space.xl, paddingTop: 14 },
  body: { paddingHorizontal: space.xl, paddingTop: 18, paddingBottom: 12 },
  drop: {
    marginTop: 18, borderRadius: radii.lg, borderWidth: 1.5, borderStyle: 'dashed',
    borderColor: 'rgba(43,38,34,0.14)', backgroundColor: 'rgba(246,241,234,0.6)',
    alignItems: 'center', justifyContent: 'center', paddingVertical: 30,
  },
  dropIcon: { width: 46, height: 46, borderRadius: radii.sm, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
  paste: {
    marginTop: 18, borderRadius: radii.lg, backgroundColor: 'rgba(239,233,222,0.7)',
    padding: 14, minHeight: 130,
  },
  pasteInput: { ...designType.body, minHeight: 90, textAlignVertical: 'top' },
  addBtn: { height: 36, paddingHorizontal: 18, borderRadius: radii.pill, marginTop: 10 },
  addedCap: { marginTop: 20, marginBottom: 8, letterSpacing: 0.8 },
  item: { borderRadius: radii.md, backgroundColor: 'rgba(239,233,222,0.7)', padding: 10, marginBottom: 10 },
  itemRow: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  itemIcon: { width: 32, height: 32, borderRadius: 10, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
  dueRow: { flexDirection: 'row', alignItems: 'center', gap: 4, marginTop: 2 },
  detailsBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, padding: 4 },
  deadline: {
    flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 10, padding: 10,
    borderRadius: radii.sm, backgroundColor: 'rgba(251,247,240,0.9)',
  },

  overlayRoot: { flex: 1, justifyContent: 'flex-start' },
  scrim: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(43,38,34,0.25)' },
  sheet: {
    margin: 22, marginTop: 90, borderRadius: radii.lg, backgroundColor: colors.bg, padding: 16,
    shadowColor: colors.text, shadowOpacity: 0.18, shadowRadius: 30, shadowOffset: { width: 0, height: 12 },
    elevation: 12,
  },
  sheetHead: { flexDirection: 'row', alignItems: 'center' },
  sheetTag: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: colors.primary, borderRadius: radii.sm, paddingHorizontal: 10, paddingVertical: 6 },
  sheetTagText: { color: colors.white, fontSize: 11, fontWeight: '700', letterSpacing: 0.8 },
  close: { width: 26, height: 26, borderRadius: 13, backgroundColor: 'rgba(239,233,222,0.9)', alignItems: 'center', justifyContent: 'center' },
  monthRow: { flexDirection: 'row', alignItems: 'center', marginTop: 16, marginBottom: 8 },
  arrow: { width: 30, height: 30, borderRadius: 10, backgroundColor: 'rgba(239,233,222,0.9)', alignItems: 'center', justifyContent: 'center' },
  week: { flexDirection: 'row', marginTop: 8 },
  grid: { flexDirection: 'row', flexWrap: 'wrap' },
  cell: { width: `${100 / 7}%`, textAlign: 'center' },
  dayCell: { height: 34, alignItems: 'center', justifyContent: 'center', borderRadius: 10 },
  dayOn: { backgroundColor: 'rgba(18,99,86,0.14)' },

  loading: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  loadBrain: { width: 62, height: 66, marginBottom: 26 },
  progressTrack: { height: 4, borderRadius: 2, width: '100%', backgroundColor: 'rgba(43,38,34,0.10)', overflow: 'hidden' },
  progressFill: { height: 4, borderRadius: 2, backgroundColor: colors.primary },
});

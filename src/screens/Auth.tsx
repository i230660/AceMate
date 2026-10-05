import React, { useEffect, useRef, useState } from 'react';
import { StyleSheet, Text, TextInput, View } from 'react-native';
import { useNavigation } from '@react-navigation/native';
import Animated, { FadeIn, useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { Screen } from '../components/Screen';
import { TextField } from '../components/TextField';
import { PrimaryButton, LinkButton } from '../components/Buttons';
import { Tappable } from '../components/Tappable';
import { rEasing } from '../motion/hooks';
import { colors, radii, space, type } from '../theme';

// Shared layout for the auth screens: title, subtitle, then the form
function AuthShell({
  title, subtitle, children,
}: { title: string; subtitle: string; children: React.ReactNode }) {
  return (
    <Screen>
      <Animated.View entering={FadeIn.duration(300)} style={styles.head}>
        <Text style={type.h1}>{title}</Text>
        <Text style={[type.sub, { marginTop: 6 }]}>{subtitle}</Text>
      </Animated.View>
      {children}
    </Screen>
  );
}

// "or" divider line
function OrDivider() {
  return (
    <View style={styles.orRow}>
      <View style={styles.rule} />
      <Text style={[type.sub, { marginHorizontal: 10 }]}>or</Text>
      <View style={styles.rule} />
    </View>
  );
}

// "Continue with Google" button (not connected to anything)
function GoogleButton() {
  return (
    <Tappable style={styles.google}>
      <View style={styles.gMark}><Text style={styles.gLetter}>G</Text></View>
      <Text style={[type.body, { fontWeight: '600' }]}>Continue with Google</Text>
    </Tappable>
  );
}

// Sign-in form; the button enables once email and password are filled
export function SignIn() {
  const nav = useNavigation<any>();
  const [email, setEmail] = useState('');
  const [pw, setPw] = useState('');
  const ready = !!email && !!pw;
  return (
    <AuthShell title="Welcome back." subtitle="Sign in to continue your session.">
      <View style={{ gap: space.md }}>
        <TextField placeholder="Email address" value={email} onChangeText={setEmail}
          autoCapitalize="none" keyboardType="email-address" />
        <TextField placeholder="Password" value={pw} onChangeText={setPw} secure />
      </View>
      <View style={{ alignItems: 'flex-end', marginTop: 10 }}>
        <LinkButton label="Forgot password?" onPress={() => nav.navigate('ForgotPassword')} />
      </View>
      <OrDivider />
      <GoogleButton />
      <View style={styles.spacer} />
      <PrimaryButton label="Sign In" disabled={!ready} onPress={() => nav.navigate('Home')} />
      <View style={styles.footer}>
        <Text style={type.sub}>{'Don’t have an account? '}</Text>
        <LinkButton label="Sign up" onPress={() => nav.navigate('SignUp')} />
      </View>
    </AuthShell>
  );
}

// Sign-up form; the button enables once passwords match
export function SignUp() {
  const nav = useNavigation<any>();
  const [email, setEmail] = useState('');
  const [pw, setPw] = useState('');
  const [pw2, setPw2] = useState('');
  const ready = !!email && !!pw && pw === pw2;
  return (
    <AuthShell title="Create Your Account." subtitle="Start studying smarter, one step at a time.">
      <View style={{ gap: space.md }}>
        <TextField placeholder="Email address" value={email} onChangeText={setEmail}
          autoCapitalize="none" keyboardType="email-address" />
        <TextField placeholder="Password" value={pw} onChangeText={setPw} secure />
        <TextField placeholder="Confirm Password" value={pw2} onChangeText={setPw2} secure />
      </View>
      <OrDivider />
      <GoogleButton />
      <View style={styles.spacer} />
      <PrimaryButton label="Create Account" disabled={!ready} onPress={() => nav.navigate('OnboardingName')} />
      <View style={styles.footer}>
        <Text style={type.sub}>{'Already have an account? '}</Text>
        <LinkButton label="Login" onPress={() => nav.navigate('SignIn')} />
      </View>
    </AuthShell>
  );
}

// Asks for the account email, then goes to code entry
export function ForgotPassword() {
  const nav = useNavigation<any>();
  const [email, setEmail] = useState('');
  return (
    <AuthShell title="Forgot Password." subtitle="Enter the email associated with your account.">
      <TextField placeholder="Email address" value={email} onChangeText={setEmail}
        autoCapitalize="none" keyboardType="email-address" />
      <View style={styles.spacer} />
      <PrimaryButton label="Continue" disabled={!email} onPress={() => nav.navigate('VerifyCode', { email })} />
    </AuthShell>
  );
}

// 4-digit code entry with a 60-second resend countdown
export function VerifyCode({ route }: any) {
  const nav = useNavigation<any>();
  const email = route?.params?.email ?? 'anaya08@gmail.com';
  const [digits, setDigits] = useState(['', '', '', '']);
  const refs = useRef<(TextInput | null)[]>([]);
  const [left, setLeft] = useState(60);

  useEffect(() => {
    if (left <= 0) return;
    const id = setTimeout(() => setLeft((s) => s - 1), 1000);
    return () => clearTimeout(id);
  }, [left]);

  // save one digit and move focus to the next box
  const set = (i: number, v: string) => {
    const d = [...digits];
    d[i] = v.slice(-1);
    setDigits(d);
    if (v && i < 3) refs.current[i + 1]?.focus();
  };

  return (
    <AuthShell title="Enter Verification Code." subtitle={`Verification code has been sent to ${email}`}>
      <View style={styles.otpRow}>
        {digits.map((d, i) => (
          <OtpBox key={i} value={d} onChangeText={(v: string) => set(i, v)}
            inputRef={(r: TextInput | null) => { refs.current[i] = r; }} />
        ))}
      </View>
      <Text style={[type.sub, { marginTop: 12 }]}>
        {'Resend the code in '}
        <Text style={{ color: colors.primary, fontWeight: '700' }}>{left}</Text>
      </Text>
      <View style={styles.spacer} />
      <PrimaryButton label="Continue" disabled={digits.some((d) => !d)}
        onPress={() => nav.navigate('ResetPassword')} />
    </AuthShell>
  );
}

// One code box that grows slightly and turns teal when focused
function OtpBox({ value, onChangeText, inputRef }: {
  value: string; onChangeText: (v: string) => void; inputRef: (r: TextInput | null) => void;
}) {
  const f = useSharedValue(0);
  const ring = useAnimatedStyle(() => ({
    borderColor: f.value ? colors.primary : 'rgba(0,0,0,0.05)',
    transform: [{ scale: 1 + f.value * 0.04 }],
  }));
  const set = (v: number) => { f.value = withTiming(v, { duration: 200, easing: rEasing('EASE_OUT') }); };
  return (
    <Animated.View style={[styles.otp, ring]}>
      <TextInput ref={inputRef} value={value} onChangeText={onChangeText} keyboardType="number-pad"
        maxLength={1} style={styles.otpText} onFocus={() => set(1)} onBlur={() => set(0)} />
    </Animated.View>
  );
}

// New password form; returns to Sign In
export function ResetPassword() {
  const nav = useNavigation<any>();
  const [pw, setPw] = useState('');
  const [pw2, setPw2] = useState('');
  return (
    <AuthShell title="Reset Password." subtitle="Enter your new password.">
      <View style={{ gap: space.md }}>
        <TextField placeholder="Password" value={pw} onChangeText={setPw} secure />
        <TextField placeholder="Confirm Password" value={pw2} onChangeText={setPw2} secure />
      </View>
      <View style={styles.spacer} />
      <PrimaryButton label={pw ? 'Set Password' : 'Continue'} disabled={!pw || pw !== pw2}
        onPress={() => nav.navigate('SignIn')} />
    </AuthShell>
  );
}

const styles = StyleSheet.create({
  head: { marginTop: 48, marginBottom: 28 },
  orRow: { flexDirection: 'row', alignItems: 'center', marginVertical: 18 },
  rule: { flex: 1, height: 1, backgroundColor: 'rgba(43,38,34,0.12)' },
  google: {
    height: 52, borderRadius: radii.md, backgroundColor: 'rgba(239,233,222,0.75)',
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 10,
  },
  gMark: { width: 22, height: 22, borderRadius: 11, backgroundColor: colors.white, alignItems: 'center', justifyContent: 'center' },
  gLetter: { fontWeight: '800', color: '#4285F4', fontSize: 14 },
  spacer: { flex: 1 },
  footer: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', marginTop: 14, marginBottom: 8 },
  otpRow: { flexDirection: 'row', gap: 12 },
  otp: {
    width: 62, height: 62, borderRadius: radii.md, borderWidth: 1.5,
    backgroundColor: 'rgba(239,233,222,0.6)', alignItems: 'center', justifyContent: 'center',
  },
  otpText: { fontSize: 20, fontWeight: '600', color: colors.text, textAlign: 'center', width: '100%', height: '100%' },
});

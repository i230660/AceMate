import { StackCardInterpolationProps, StackCardStyleInterpolator } from '@react-navigation/stack';
import type { Transition } from './figma';

// Fades the new screen in
const dissolve: StackCardStyleInterpolator = ({ current }) => ({
  cardStyle: { opacity: current.progress },
});

// Fades the new screen in quickly while it grows from 98% to full size
const smartAnimate: StackCardStyleInterpolator = ({ current }) => ({
  cardStyle: {
    opacity: current.progress.interpolate({ inputRange: [0, 0.35, 1], outputRange: [0, 0.85, 1] }),
    transform: [
      { scale: current.progress.interpolate({ inputRange: [0, 1], outputRange: [0.98, 1] }) },
    ],
  },
});

// Which axis a slide moves along, and whether it comes from the start or end of it
const axis = (d: Transition['direction']) => (d === 'TOP' || d === 'BOTTOM' ? 'y' : 'x');
const sign = (d: Transition['direction']) => (d === 'TOP' || d === 'LEFT' ? -1 : 1);

// Slides the new screen in from one edge
const moveIn = (t: Transition): StackCardStyleInterpolator => ({
  current, layouts,
}: StackCardInterpolationProps) => {
  const a = axis(t.direction);
  const distance = (a === 'y' ? layouts.screen.height : layouts.screen.width) * sign(t.direction);
  const translate = current.progress.interpolate({
    inputRange: [0, 1],
    outputRange: [distance, 0],
  });
  return { cardStyle: { transform: [a === 'y' ? { translateY: translate } : { translateX: translate }] } };
};

// Slides the new screen in a full screen-length along its axis
const push = (t: Transition): StackCardStyleInterpolator => ({
  current, layouts,
}: StackCardInterpolationProps) => {
  const a = axis(t.direction);
  const size = a === 'y' ? layouts.screen.height : layouts.screen.width;
  const translate = current.progress.interpolate({
    inputRange: [0, 1],
    outputRange: [size * sign(t.direction), 0],
  });
  return { cardStyle: { transform: [a === 'y' ? { translateY: translate } : { translateX: translate }] } };
};

// Picks the screen animation for a transition type
export function interpolatorFor(t: Transition): StackCardStyleInterpolator {
  switch (t.type) {
    case 'DISSOLVE': return dissolve;
    case 'MOVE_IN':
    case 'MOVE_OUT':
    case 'SLIDE_IN': return moveIn(t);
    case 'PUSH': return push(t);
    case 'INSTANT': return () => ({ cardStyle: {} });
    case 'SMART_ANIMATE':
    default: return smartAnimate;
  }
}

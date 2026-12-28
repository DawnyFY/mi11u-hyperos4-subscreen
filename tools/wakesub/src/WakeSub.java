import android.os.IBinder;
import android.os.SystemClock;
import android.view.KeyEvent;
import java.lang.reflect.Method;

public class WakeSub {
    public static void main(String[] args) throws Exception {
        int displayId = args.length > 0 ? Integer.parseInt(args[0]) : 1;
        long now = SystemClock.uptimeMillis();
        KeyEvent down = new KeyEvent(now, now, KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_WAKEUP, 0);
        KeyEvent up = new KeyEvent(now, now + 1, KeyEvent.ACTION_UP, KeyEvent.KEYCODE_WAKEUP, 0);
        Method setDisp = KeyEvent.class.getMethod("setDisplayId", int.class);
        setDisp.invoke(down, displayId);
        setDisp.invoke(up, displayId);
        Class<?> img = Class.forName("android.hardware.input.InputManagerGlobal");
        Object gm = img.getMethod("getInstance").invoke(null);
        Method inject = img.getMethod("injectInputEvent", android.view.InputEvent.class, int.class);
        Boolean ok1 = (Boolean) inject.invoke(gm, down, 2);
        Boolean ok2 = (Boolean) inject.invoke(gm, up, 2);
        System.out.println("WakeSub display=" + displayId + " inject=" + ok1 + "/" + ok2);
    }
}

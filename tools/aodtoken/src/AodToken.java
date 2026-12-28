import android.os.IBinder;
import java.lang.reflect.Method;

public class AodToken {
    public static void main(String[] args) throws Exception {
        String mode = args.length > 0 ? args[0] : "acquire";
        int displayId = args.length > 1 ? Integer.parseInt(args[1]) : 1;
        Class<?> sm = Class.forName("android.os.ServiceManager");
        IBinder binder = (IBinder) sm.getMethod("getService", String.class).invoke(null, "window");
        Class<?> stub = Class.forName("android.view.IWindowManager$Stub");
        Object wm = stub.getMethod("asInterface", IBinder.class).invoke(null, binder);
        String name = "acquire".equals(mode) ? "acquireRearAodSleepToken" : "releaseRearAodSleepToken";
        Class<?> iface = Class.forName("android.view.IWindowManager");
        Method m = iface.getMethod(name, int.class);
        m.invoke(wm, displayId);
        System.out.println("AodToken " + name + "(" + displayId + ") ok");
    }
}

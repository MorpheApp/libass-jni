import io.github.itolkien.captionass.AssSession;
import java.io.IOException;
public final class ApiTest {
    private static void invalid(byte[] data, String[] names, byte[][] fonts) throws Exception {
        try {
            AssSession.open(data, names, fonts);
            throw new AssertionError("Accepted invalid data");
        } catch (IllegalArgumentException expected) {
        }
    }
    public static void main(String[] args) throws Exception {
        invalid(null, new String[0], new byte[0][]);
        invalid(new byte[0], new String[0], new byte[0][]);
        invalid(new byte[1048577], new String[0], new byte[0][]);
        invalid(new byte[1], new String[1], new byte[0][]);
        invalid(new byte[1], new String[] {"font"}, new byte[][] {new byte[2097153]});
        if (AssSession.isAvailable())
            throw new AssertionError("Expected no Android bridge on this JVM");
        try {
            AssSession.open(new byte[1], new String[0], new byte[0][]);
            throw new AssertionError();
        } catch (IOException expected) {
        }
        System.out.println("Input validation and absent-library isolation: PASS");
    }
}

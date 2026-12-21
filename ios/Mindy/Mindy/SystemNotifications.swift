import SwiftUI
import UserNotifications

/// 시스템 알림은 앱 바깥에서 표시하고, 탭했을 때만 제안을 연다.
final class SystemNotifications: NSObject, UIApplicationDelegate, UNUserNotificationCenterDelegate, ObservableObject {
    @Published var pendingProposalID: String?

    func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil
    ) -> Bool {
        UNUserNotificationCenter.current().delegate = self
        return true
    }

    func requestPermission() async {
        do {
            _ = try await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound, .badge])
        } catch {
            print("알림 권한 요청 실패: \(error.localizedDescription)")
        }
    }

    // 앱이 열려 있으면 기존 앱 내 배너만 보여 중복을 피한다.
    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        willPresent notification: UNNotification,
        withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void
    ) {
        completionHandler([])
    }

    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        didReceive response: UNNotificationResponse,
        withCompletionHandler completionHandler: @escaping () -> Void
    ) {
        let proposalID = response.notification.request.content.userInfo["proposal_id"] as? String
        DispatchQueue.main.async { self.pendingProposalID = proposalID }
        completionHandler()
    }
}
